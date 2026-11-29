"""PushPlus 全平台消息推送渠道：https://www.pushplus.plus 第三方消息中转。

一次对接覆盖微信 / 手机App / 浏览器插件 / QQ / 企业微信 / 邮箱 / webhook（钉钉、
飞书、bark、Gotify、server酱等）——无需为每个平台单独开发适配器。

接入要点（官方文档 2026-11 口径）：

- 单渠道走 /send（带 channel 参数）；多渠道走 /batchSend 扇出（channel 逗号分隔，
  按渠道数计请求次数）。接口异步：code=200 只代表受理，真正发送结果凭流水号
  查询或回调；本渠道受理即视为成功（与 Outbox 重试语义一致，受理失败才重试，
  避免对同一消息重复推送）。
- 渠道配置编码（option）：cp/webhook/mail/qq 渠道需在 PushPlus 个人中心「渠道设置」
  预先创建；多渠道时逗号分隔与 channels 一一对应，不需要的渠道留空占位。
- to 参数语义随渠道不同：公众号/QQ 为好友令牌、企业微信(cp)为用户 id；
  webhook/app/extension/mail 渠道不使用 to（目标在 PushPlus 后台配置），不传。
- 限流（实名免费用户）：微信渠道 200 条/日、1 分钟 5 条、相同内容 1 小时 3 条
  （多渠道按渠道数累计）。返回码 900=账号受限，继续请求只会加重受限——收到后
  熔断当日剩余投递（内存态，重启即恢复，与登录限流同口径）。
- 903=token 无效、905=未实名，都属配置问题：直接落 FAILED 终态并写明原因，
  不空耗 5 次重试。
- 出站 SSRF 防护：仅允许 http/https；发送前校验 host 并拒绝环回/私有/保留地址
  （逐跳事件钩子，防 DNS rebinding），与 webhook 渠道同口径。
"""

from __future__ import annotations

import logging

import threading

from datetime import date

from urllib.parse import urlparse

import httpx

from app.channels.base import ChannelAdapter

from app.core.config import PushPlusConfig

logger = logging.getLogger("channel.pushplus")

# 受理后直接终态（不重试）的返回码：配置错误或账号受限，重试无意义
NO_RETRY_CODES = {903, 905, 900}

# 官方渠道枚举（2026-11 文档口径）；sms/voice 收费，管理台标注后允许勾选
PUSHPLUS_CHANNELS = {
    "wechat": "微信公众号",
    "app": "手机App",
    "extension": "浏览器插件/桌面端",
    "webhook": "Webhook（钉钉/飞书/bark 等）",
    "clawbot": "微信 ClawBot",
    "cmcc": "移动 ClawBot",
    "qq": "QQ 机器人",
    "cp": "企业微信应用",
    "mail": "邮箱",
    "sms": "短信（收费）",
    "voice": "语音（收费）",
}

# to 参数适用的渠道：公众号/QQ 为好友令牌、企业微信为用户 id；
# webhook/app/extension/mail 渠道目标在 PushPlus 后台配置，to 不生效也不传
TO_SUPPORTED_CHANNELS = {"wechat", "qq", "cp"}


def _assert_safe_endpoint(url: str) -> None:

    """出站地址校验：仅 http/https，且解析结果不得落在环回/私有/保留网段。"""

    u = urlparse(url)

    if u.scheme not in ("http", "https") or not u.hostname:

        raise ValueError(f"PushPlus 接口地址必须是 http/https：{url}")

    import ipaddress

    import socket

    infos = socket.getaddrinfo(u.hostname, u.port or (443 if u.scheme == "https" else 80))

    for info in infos:

        ip = ipaddress.ip_address(info[4][0])

        if ip.is_loopback or ip.is_private or ip.is_link_local or ip.is_reserved or ip.is_multicast:

            raise ValueError(f"PushPlus 接口地址 {u.hostname} 解析到内网地址 {ip}，已拒绝")


def _guard_private_hop(request: httpx.Request) -> None:

    """重定向逐跳校验（防 DNS rebinding）：每跳重新解析并拒绝内网地址。"""

    u = urlparse(str(request.url))

    host = u.hostname or ""

    import ipaddress

    import socket

    try:

        infos = socket.getaddrinfo(host, u.port or 443)

    except OSError as exc:

        raise httpx.RequestError(f"resolve failed {host}: {exc}") from exc

    for info in infos:

        ip = ipaddress.ip_address(info[4][0])

        if ip.is_loopback or ip.is_private or ip.is_link_local or ip.is_reserved or ip.is_multicast:

            raise httpx.RequestError(f"SSRF guard: {host} resolved to non-public address {ip}")


def _batch_url(api_url: str) -> str:

    """由 /send 接口地址派生多渠道 /batchSend 地址（兼容自定义接口地址）。"""

    if "/send" in api_url:

        return api_url.replace("/send", "/batchSend")

    return api_url.rstrip("/") + "/batchSend"


class PushPlusAdapter(ChannelAdapter):

    name = "pushplus"

    display_name = "PushPlus"

    ready = False

    def __init__(self, cfg: PushPlusConfig):

        self.cfg = cfg

        self._stop_event = threading.Event()

        self._blocked_date: date | None = None  # 收到 900 后当日熔断

    def _run(self) -> None:

        """无长连接：标记就绪后挂起等待 stop。"""

        self.ready = True

        self._stop_event.wait()

    def stop(self) -> None:

        self.ready = False

        self._stop_event.set()

    def _post(self, url: str, body: dict) -> dict:

        _assert_safe_endpoint(url)

        with httpx.Client(follow_redirects=True, event_hooks={"request": [_guard_private_hop]}, timeout=15) as client:

            resp = client.post(url, json=body)

        return resp.json() if resp.headers.get("content-type", "").startswith("application/json") else {}

    def send_card(self, receiver_id: str, title: str, content: str, url: str = "", ticket_id: int | None = None) -> None:

        """receiver_id 为 PushPlus 用户标识（用户管理里填在邮箱字段）。

        失败抛异常由 Outbox 重试；NO_RETRY_CODES 落终态异常（flush 侧识别后不重试）。
        """

        if not self.cfg.token:

            raise RuntimeError("PushPlus token 未配置")

        today = date.today()

        if self._blocked_date == today:

            raise RuntimeError("PushPlus 账号今日已受限（code 900 熔断中），明日自动恢复")

        channels = [c for c in (self.cfg.channels or ["wechat"]) if c]

        body: dict = {

            "token": self.cfg.token,

            "title": (title or "工单通知")[:100],  # 官方标题上限 100 字

            "content": content,

            "template": self.cfg.template,

        }

        # to 仅对 公众号/QQ/企业微信 渠道生效（好友令牌/企微用户 id）；其余渠道目标在后台配置

        if receiver_id and any(c in TO_SUPPORTED_CHANNELS for c in channels):

            body["to"] = receiver_id

        if url:

            body["content"] += f'<br><br><a href="{url}">查看工单</a>'

        if len(channels) == 1:

            # 单渠道：/send 接口（带 channel，不再固定微信）

            body["channel"] = channels[0]

            if self.cfg.option:

                body["option"] = self.cfg.option

            data = self._post(self.cfg.api_url, body)

            code = data.get("code")

        else:

            # 多渠道：/batchSend 扇出，option 逗号分隔与渠道一一对应（不需要的留空占位）

            body["channel"] = ",".join(channels)

            if self.cfg.option:

                body["option"] = self.cfg.option

            data = self._post(_batch_url(self.cfg.api_url), body)

            code = data.get("code")

            if code == 200 and isinstance(data.get("data"), list):

                # 部分渠道受理失败：记录告警但不重试整条消息（避免其它渠道重复推送）

                failed = [x for x in data["data"] if isinstance(x, dict) and x.get("code") != 200]

                if failed:

                    logger.warning("PushPlus 多渠道部分受理失败: %s", [(x.get("channel"), x.get("code")) for x in failed])

        if code == 200:

            return  # 受理成功（异步发送，结果凭流水号/回调，不在此跟踪）

        msg = data.get("msg") or "HTTP 错误"

        if code in NO_RETRY_CODES:

            if code == 900:

                self._blocked_date = today  # 当日熔断，避免加重账号受限

                logger.warning("PushPlus 返回 900（账号受限），今日剩余投递熔断")

            raise PushPlusConfigError(f"PushPlus 返回 {code}：{msg}")

        raise RuntimeError(f"PushPlus 返回 {code}：{msg}")

    def reply_chat(self, chat_id: str, content: str) -> None:

        self.send_card(chat_id, "工单通知", content, url="")

    def meta(self) -> dict:

        # 卡片展示实际勾选的推送渠道中文名（如「推送渠道：微信公众号、手机App」）

        names = [PUSHPLUS_CHANNELS.get(c, c) for c in (self.cfg.channels or ["wechat"])]

        return {

            "name": self.name,

            "display_name": self.display_name,

            "ready": self.ready,

            "mode": "推送渠道：" + "、".join(names),

        }


class PushPlusConfigError(RuntimeError):

    """配置类失败（token 无效/未实名/账号受限）：flush 捕获后直接落 FAILED，不重试。"""

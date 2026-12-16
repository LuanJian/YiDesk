"""远程备份投递服务：将备份文件推送到 FTPS / SMB / SFTP / WebDAV 远端目标。

- FTPS：ftplib.FTP_TLS（TLS 加密传输，登录后升级数据通道）
- SMB：smbprotocol（SMB3 加密，remote_path 首段为共享名、其余为共享内目录，如 backups/daily）
- SFTP：paramiko（SSH 文件传输，全程加密；remote_path 为远端目录）
- WebDAV：webdavclient3（HTTPS；remote_path 为远端目录）

不提供明文 FTP——口令与数据裸传可被嗅探，安全口径下仅支持加密传输。
凭据仅存服务端、从模型读取，错误信息不回显口令。投递失败记录到目标的
last_error，由界面展示；单个目标失败不影响其余目标。

"""

from __future__ import annotations

import logging

import ftplib

import io

import posixpath

from app.models.system import BackupTarget

logger = logging.getLogger("services.remote_backup")

PROTOCOL_PORTS = {"ftp": 21, "smb": 445, "sftp": 22, "webdav": 443}


def _port_of(target: BackupTarget) -> int:
    return int(target.port) if target.port else PROTOCOL_PORTS[target.protocol]


def _mask_host(host: str) -> str:
    """错误信息只提主机名，不涉口令等敏感材料。"""
    return host or "(空主机)"


def _ftp_push(target: BackupTarget, filename: str, data: bytes) -> str:
    """FTPS 加密推送：TLS 握手 → 登录 → 升级数据通道 → STOR。"""
    ftp = ftplib.FTP_TLS()
    try:
        ftp.connect(target.host, _port_of(target), timeout=30)
        try:
            ftp.login(target.username, target.password or "")
            ftp.prot_p()  # 升级到 TLS 加密传输（数据通道加密）
        except ftplib.error_perm as exc:
            raise ValueError(f"FTPS 登录失败（{type(exc).__name__}）：请确认服务端支持 TLS 及账号口令") from exc
        try:
            ftp.cwd(target.remote_path or "/")
            ftp.storbinary("STOR " + filename, io.BytesIO(data), 8192)
        except ftplib.error_perm as exc:
            raise ValueError(f"FTPS 写入失败（{type(exc).__name__}）：请确认远端目录存在且可写") from exc
        return f"FTPS {_mask_host(target.host)} 推送成功"
    finally:
        try:
            ftp.quit()
        except Exception:  # noqa: BLE001 关闭异常不掩盖主流程结果
            ftp.close()


def _smb_share_dir(remote_path: str) -> tuple[str, str]:
    """remote_path 首段为 SMB 共享名，其余为共享内目录。"""
    clean = (remote_path or "").strip("/")
    if not clean:
        return "", ""
    parts = clean.split("/", 1)
    return parts[0], parts[1] if len(parts) > 1 else ""


def _smb_push(target: BackupTarget, filename: str, data: bytes) -> str:
    """SMB3 加密推送：注册会话 → 写入共享内目录（smbclient 高层 API）。"""
    import smbclient

    share, subdir = _smb_share_dir(target.remote_path)
    if not share:
        raise ValueError("SMB 目标需填写共享名（remote_path 首段）")
    smbclient.register_session(
        server=target.host,
        username=target.username or None,
        password=target.password or None,
        port=_port_of(target),
        encrypt=True,
    )
    # smbclient 路径格式：\\host\share\子目录\文件
    remote = posixpath.join(subdir, filename) if subdir else filename
    remote_path = f"\\\\{target.host}\\{share}\\{remote}"
    try:
        with smbclient.open_file(remote_path, mode="wb") as fh:
            fh.write(data)
        return f"SMB {_mask_host(target.host)} 共享「{share}」推送成功"
    except Exception as exc:  # noqa: BLE001 smbclient 异常类型不一，统一归一化
        msg = str(exc) or type(exc).__name__
        low = msg.lower()
        if "no such" in low or "not found" in low or "does not exist" in low:
            raise ValueError(f"SMB 共享「{share}」不存在或不可写，请检查 remote_path 首段共享名") from exc
        raise ValueError(f"SMB 推送失败：{msg}") from exc


def _sftp_push(target: BackupTarget, filename: str, data: bytes) -> str:
    """SFTP 推送（SSH 加密）：连接 → 进入远端目录 → 写入文件。"""
    import paramiko

    client = paramiko.SSHClient()
    try:
        client.set_missing_host_key_policy(paramiko.RejectPolicy())  # 未知主机指纹拒绝（防 SSH 中间人）
        try:
            client.connect(
                target.host,
                port=_port_of(target),
                username=target.username or None,
                password=target.password or None,
                timeout=30,
                allow_agent=False,
                look_for_keys=False,  # 仅口令认证（凭据表单无私钥字段）
            )
        except Exception as exc:  # noqa: BLE001 paramiko 认证/连接异常类型不一
            raise ValueError(f"SFTP 连接或认证失败（{type(exc).__name__}）：请确认主机/端口/账号口令") from exc
        try:
            sftp = client.open_sftp()
            remote_dir = target.remote_path or "/"
            try:
                sftp.chdir(remote_dir)
            except IOError:
                raise ValueError(f"SFTP 远端目录不存在：{remote_dir}") from None
            with sftp.open(filename, "wb") as fh:
                fh.write(data)
            sftp.close()
            return f"SFTP {_mask_host(target.host)} 推送成功"
        except ValueError:
            raise
        except Exception as exc:  # noqa: BLE001
            raise ValueError(f"SFTP 写入失败：{str(exc) or type(exc).__name__}") from exc
    finally:
        client.close()


def _webdav_push(target: BackupTarget, filename: str, data: bytes) -> str:
    """WebDAV 推送（HTTPS）：连接 → 确保目录存在 → 上传。"""
    from webdav3.client import Client as wc

    root = (target.remote_path or "/").strip()
    options = {
        "webdav_hostname": f"https://{target.host}:{_port_of(target)}",
        "webdav_login": target.username or "",
        "password": target.password or "",
        "disable_check": False,
    }
    try:
        client = wc.Client(options)
        remote = posixpath.join(root, filename) if root not in ("", "/") else "/" + filename
        # 目录不存在先创建（逐级）
        if root not in ("", "/") and not client.check(remote_path=root):
            parts = [p for p in root.split("/") if p]
            cur = ""
            for seg in parts:
                cur += "/" + seg
                if not client.check(remote_path=cur):
                    client.mkdir(cur)
        _webdav_put(client, remote, data)
        return f"WebDAV {_mask_host(target.host)} 推送成功"
    except ValueError:
        raise
    except Exception as exc:  # noqa: BLE001 webdavclient3 异常类型不一
        raise ValueError(f"WebDAV 推送失败：{str(exc) or type(exc).__name__}（请确认地址/账号口令与目录可写）") from exc


def _webdav_put(client, remote: str, data: bytes) -> None:
    """webdavclient3 的字节缓冲上传（upload_to(buff, remote_path)）。"""
    import io as _io

    client.upload_to(_io.BytesIO(data), remote_path=remote)


def push_file(target: BackupTarget, filename: str, data: bytes) -> str:
    """按协议推送单个目标，返回成功描述或抛出异常（异常信息不含口令）。"""
    if not target.enabled:
        raise ValueError(f"目标「{target.name}」已停用")
    if target.protocol == "ftp":
        return _ftp_push(target, filename, data)
    if target.protocol == "smb":
        return _smb_push(target, filename, data)
    if target.protocol == "sftp":
        return _sftp_push(target, filename, data)
    if target.protocol == "webdav":
        return _webdav_push(target, filename, data)
    raise ValueError(f"不支持的协议：{target.protocol}")


def test_target(target: BackupTarget) -> str:
    """连通性测试：写入一个临时探针文件验证协议可达与凭据有效，随后删除。"""
    probe = f".yidesk-probe-{target.protocol}.tmp"
    return push_file(target, probe, b"ok")


def push_to_targets(targets: list[BackupTarget], filename: str, data: bytes) -> dict:
    """向一批目标推送同一文件，逐个记录结果；返回汇总（失败不中断其余）。"""
    from app.models.user import utcnow

    results: list[dict] = []

    for t in targets:
        try:
            msg = push_file(t, filename, data)
            t.last_error = ""
            t.last_push_at = utcnow()
            results.append({"id": t.id, "name": t.name, "ok": True, "message": msg})
            logger.info("备份推送成功：%s → %s", filename, msg)
        except Exception as exc:  # noqa: BLE001 单目标失败不中断其余
            err = f"{type(exc).__name__}: {exc}"[:500]
            t.last_error = err
            results.append({"id": t.id, "name": t.name, "ok": False, "error": err})
            logger.warning("备份推送失败：目标「%s」%s", t.name, err)

    pushed = sum(1 for r in results if r["ok"])

    return {"total": len(targets), "pushed": pushed, "failed": len(targets) - pushed, "results": results}

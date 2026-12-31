"""Only contact the endpoint explicitly supplied by the user."""
import json
import urllib.error
import urllib.request
from urllib.parse import urlsplit


def normalize_base_url(raw):
    url = raw.strip().rstrip("/")
    if url and "://" not in url:
        url = "https://" + url
    try:
        p = urlsplit(url)
        if (p.scheme not in ("http", "https") or not p.hostname or p.username is not None
                or p.query or p.fragment or "\\" in url or any(c.isspace() for c in url)):
            raise ValueError()
        _ = p.port
    except ValueError:
        raise ValueError("请填写有效的接口地址，不要包含密钥或查询参数。") from None
    if p.scheme != "https" and p.hostname not in ("localhost", "127.0.0.1", "::1"):
        raise ValueError("远程接口请使用 HTTPS 保护密钥。")
    for suffix in ("/chat/completions", "/responses", "/models"):
        if url.lower().endswith(suffix):
            url = url[:-len(suffix)].rstrip("/")
            break
    return url


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def request(base, key, model=None):
    if not key or not key.isascii() or any(ord(c)<33 or ord(c)>126 for c in key):
        raise ValueError("请检查 API Key，不能包含空格、换行或中文字符。")
    if model is not None and not model:
        raise ValueError("请选择或输入模型名称。")
    body = json.dumps({"model":model, "store":False, "input":"Reply with OK."}).encode() if model else None
    endpoint = "/responses" if model else "/models"
    opener = urllib.request.build_opener(NoRedirect)
    candidates = [base] if urlsplit(base).path else [base, base + "/v1"]
    for url in candidates:
        req = urllib.request.Request(url + endpoint, data=body, headers={"Authorization":"Bearer "+key, "Content-Type":"application/json"})
        try:
            with opener.open(req, timeout=35) as r:
                response = json.loads(r.read(8*1024*1024))
        except urllib.error.HTTPError as e:
            e.close()
            if e.code == 404 and url != candidates[-1]:
                continue
            hint = {
                401:"密钥无效或已过期，请核对 API Key。",
                402:"账户余额不足，请检查额度。",
                403:"无访问权限，请检查账户和模型权限。",
                404:"请核对地址及模型是否支持 Responses。" if model else "未提供模型列表，可直接填写模型名称。",
                405:"不支持该接口，请核对服务地址。",
                429:"请求过于频繁或额度不足，请稍后重试。",
            }.get(e.code,"请核对服务地址和模型，稍后重试。")
            raise ValueError(f"请求失败（HTTP {e.code}）{hint}") from None
        except TimeoutError:
            raise ValueError("连接超时，请检查网络或稍后重试。") from None
        except (OSError, urllib.error.URLError):
            raise ValueError("无法连接，请检查网络、证书和接口地址。") from None
        except (ValueError, UnicodeError):
            raise ValueError("接口未返回有效的 JSON，请检查地址是否包含 /v1。") from None
        if model:
            if (not isinstance(response, dict) or response.get("error") or
                    response.get("status") in ("failed", "cancelled") or
                    not (response.get("output") or response.get("output_text"))):
                raise ValueError("没有收到有效的 Responses 回复，请检查模型与接口。")
            return url
        items = response.get("data") or response.get("models") if isinstance(response, dict) else response
        ids = [item.get("id") if isinstance(item, dict) else item for item in items or []] if isinstance(items,list) else []
        models = sorted({s.strip() for s in ids if isinstance(s, str) and s.strip()}, key=str.casefold)
        if not models:
            raise ValueError("未获取到可用模型，请直接填写模型名称。")
        return url, models

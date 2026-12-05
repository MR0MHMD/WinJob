import logging
import requests
from django.core.cache import cache

logger = logging.getLogger(__name__)


class N8nClientError(Exception):
    """خطای ارتباط با وب‌هوک API در n8n."""


class N8nAgentClient:
    """
    کلاینت استاندارد و مرکزی اتصال جنگو به ورک‌فلوهای API در n8n.
    تمام ایجنت‌ها از این کلاینت استفاده می‌کنند تا احراز هویت، تایم‌اوت، کش و مدیریت خطا یکدست باشد.
    """

    def __init__(self, agent):
        self.agent = agent
        self.headers = {
            'X-API-Key': agent.n8n_api_key,
            'Accept': 'application/json',
        }

    def _dashboard_cache_key(self) -> str:
        return f"winagent:dashboard:{self.agent.pk}"

    def invalidate_cache(self):
        cache.delete(self._dashboard_cache_key())

    def fetch_dashboard(self, params: dict | None = None, force_refresh: bool = False) -> dict:
        use_cache = (not force_refresh) and (not params) and (self.agent.cache_ttl_seconds > 0)
        cache_key = self._dashboard_cache_key()

        if use_cache:
            cached = cache.get(cache_key)
            if cached is not None:
                return cached

        try:
            resp = requests.get(
                self.agent.n8n_dashboard_url,
                headers=self.headers,
                params=params or {},
                timeout=15,
            )
            resp.raise_for_status()
            data = resp.json()
        except requests.RequestException as exc:
            logger.warning("WinAgent n8n dashboard fetch error [%s]: %s", self.agent.slug, exc)
            raise N8nClientError('اتصال به سرور برقرار نشد. لطفاً چند لحظه بعد دوباره تلاش کنید.') from exc
        except ValueError as exc:
            logger.warning("WinAgent n8n invalid JSON [%s]: %s", self.agent.slug, exc)
            raise N8nClientError('پاسخ دریافتی از سرور ایجنت معتبر نبود.') from exc

        if not data.get('ok'):
            raise N8nClientError(data.get('error') or 'خطا در دریافت داده‌های ایجنت.')

        if use_cache:
            cache.set(cache_key, data, self.agent.cache_ttl_seconds)

        return data

    def post_action(self, url: str, payload: dict) -> dict:
        if not url:
            raise N8nClientError('آدرس وب‌هوک این عملیات در تنظیمات ایجنت ثبت نشده است.')

        try:
            resp = requests.post(
                url,
                headers={**self.headers, 'Content-Type': 'application/json'},
                json=payload,
                timeout=15,
            )
            resp.raise_for_status()
            data = resp.json()
        except requests.RequestException as exc:
            logger.warning("WinAgent n8n action error [%s]: %s", self.agent.slug, exc)
            raise N8nClientError('ارسال درخواست به سرور ایجنت ناموفق بود.') from exc
        except ValueError as exc:
            raise N8nClientError('پاسخ عملیات از سرور ایجنت معتبر نبود.') from exc

        if not data.get('ok'):
            raise N8nClientError(data.get('error') or 'عملیات در سرور ایجنت انجام نشد.')

        self.invalidate_cache()
        return data

    def fetch_media_stream(self, file_id: str):
        if not self.agent.n8n_media_url:
            raise N8nClientError('آدرس پروکسی مدیا برای این ایجنت تنظیم نشده است.')
        if not file_id:
            raise N8nClientError('شناسه فایل نامعتبر است.')

        try:
            resp = requests.get(
                self.agent.n8n_media_url,
                headers={'X-API-Key': self.agent.n8n_api_key},
                params={'file_id': file_id},
                timeout=30,
                stream=True,
            )
            resp.raise_for_status()
            return resp
        except requests.RequestException as exc:
            logger.warning("WinAgent n8n media proxy error [%s]: %s", self.agent.slug, exc)
            raise N8nClientError('دریافت فایل مدیا از سرور ایجنت ناموفق بود.') from exc

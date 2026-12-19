import os
from datetime import timedelta
from pathlib import Path
from urllib.parse import quote

from dotenv import load_dotenv

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent.parent

SECRET_KEY = os.getenv("SECRET_KEY", "dev-insecure-change-me")
DEBUG = os.getenv("DEBUG", "1") == "1"
ALLOWED_HOSTS = [h.strip() for h in os.getenv("ALLOWED_HOSTS", "*").split(",") if h.strip()]

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "corsheaders",
    "rest_framework",
    "rest_framework_simplejwt",
    "rest_framework_simplejwt.token_blacklist",
    "django_rq",
    "apps.common",
    "apps.accounts",
    "apps.bots",
    "apps.catalog",
    "apps.orders",
    "apps.inventory",
    "apps.logistics",
    "apps.boms",
    "apps.proformas",
    "apps.ordersheets",
    "apps.notifications",
    "apps.calendar_events",
    "apps.analytics",
    "apps.audit",
    "apps.console",
    "apps.approvals",
    "apps.material_arrivals",
    "apps.hs_codes",
    "apps.hs_vectors",
    "apps.archive",
    "apps.pricing",
    "apps.workspace",
    "apps.accounting",
    "apps.announcements",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "apps.common.middleware.RequestIdMiddleware",
    "apps.analytics.middleware.ServerRequestMonitorMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"

if os.getenv("USE_SQLITE", "0") == "1":
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": BASE_DIR / "db.sqlite3",
        }
    }
else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.postgresql",
            "NAME": os.getenv("DB_NAME", "erp"),
            "USER": os.getenv("DB_USER", "erp_user"),
            "PASSWORD": os.getenv("DB_PASSWORD", "erp_password"),
            "HOST": os.getenv("DB_HOST", "localhost"),
            "PORT": os.getenv("DB_PORT", "5432"),
        }
    }
    if os.getenv("HS_VECTOR_DB_HOST"):
        DATABASES["hs_vector"] = {
            "ENGINE": "django.db.backends.postgresql",
            "NAME": os.getenv("HS_VECTOR_DB_NAME", "hs_vector"),
            "USER": os.getenv("HS_VECTOR_DB_USER", "hs_vector_user"),
            "PASSWORD": os.getenv("HS_VECTOR_DB_PASSWORD", "hs_vector_password"),
            "HOST": os.getenv("HS_VECTOR_DB_HOST"),
            "PORT": os.getenv("HS_VECTOR_DB_PORT", "5432"),
        }

DATABASE_ROUTERS = ["apps.hs_vectors.router.HsVectorRouter"]


CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "LOCATION": "erp-local",
    }
}

REDIS_HOST = os.getenv("REDIS_HOST")
REDIS_PORT = int(os.getenv("REDIS_PORT", "6379"))
REDIS_PASSWORD = os.getenv("REDIS_PASSWORD", "")
# 口令可能含 @ : / 等字符，拼进 URL 前必须转义，否则会被当成 host 分隔符
REDIS_AUTH_PART = f":{quote(REDIS_PASSWORD, safe='')}@" if REDIS_PASSWORD else ""

if REDIS_HOST:
    CACHES = {
        "default": {
            "BACKEND": "django.core.cache.backends.redis.RedisCache",
            "LOCATION": f"redis://{REDIS_AUTH_PART}{REDIS_HOST}:{REDIS_PORT}/1",
        }
    }

RQ_QUEUES = {
    "pdf": {
        "HOST": REDIS_HOST or "localhost",
        "PORT": REDIS_PORT,
        "DB": 2,
        "PASSWORD": REDIS_PASSWORD,
        "DEFAULT_TIMEOUT": 300,
    },
    "notify": {
        "HOST": REDIS_HOST or "localhost",
        "PORT": REDIS_PORT,
        "DB": 2,
        "PASSWORD": REDIS_PASSWORD,
        "DEFAULT_TIMEOUT": 120,
    },
    "hs": {
        "HOST": REDIS_HOST or "localhost",
        "PORT": REDIS_PORT,
        "DB": 2,
        "PASSWORD": REDIS_PASSWORD,
        "DEFAULT_TIMEOUT": 3600,
    },
    "archive": {
        "HOST": REDIS_HOST or "localhost",
        "PORT": REDIS_PORT,
        "DB": 2,
        "PASSWORD": REDIS_PASSWORD,
        "DEFAULT_TIMEOUT": 600,
    },
}

# Optional local fallback for archive quote extraction (dev/pilot).
ARCHIVE_ORDERS_ROOT = os.getenv("ARCHIVE_ORDERS_ROOT", "")

GOTENBERG_URL = os.getenv("GOTENBERG_URL", "")
GOTENBERG_CONVERT_MAX_BYTES = int(os.getenv("GOTENBERG_CONVERT_MAX_BYTES", str(20 * 1024 * 1024)))
GOTENBERG_CONVERT_TIMEOUT = int(os.getenv("GOTENBERG_CONVERT_TIMEOUT", "120"))

# 工作台天气（Open-Meteo；默认东莞）
WEATHER_LAT = float(os.getenv("WEATHER_LAT", "23.02"))
WEATHER_LON = float(os.getenv("WEATHER_LON", "113.75"))
WEATHER_CITY = os.getenv("WEATHER_CITY", "东莞")
WEATHER_CACHE_SECONDS = int(os.getenv("WEATHER_CACHE_SECONDS", "1800"))
WEATHER_TIMEOUT_SECONDS = float(os.getenv("WEATHER_TIMEOUT_SECONDS", "3"))
# 历史天气一次可能取一整年，超时放宽
WEATHER_HISTORY_TIMEOUT_SECONDS = float(os.getenv("WEATHER_HISTORY_TIMEOUT_SECONDS", "20"))
# 汇率：exchangerate.host，密钥只放环境变量（.env），不要写进代码
EXCHANGE_API_KEY = os.getenv("EXCHANGE_API_KEY", "")
EXCHANGE_TIMEOUT_SECONDS = float(os.getenv("EXCHANGE_TIMEOUT_SECONDS", "5"))
EXCHANGE_RETRY_SECONDS = int(os.getenv("EXCHANGE_RETRY_SECONDS", "1800"))


AUTH_USER_MODEL = "accounts.User"

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "zh-hans"
TIME_ZONE = "Asia/Shanghai"
USE_I18N = True
USE_TZ = True

STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
MEDIA_URL = "/media/"
MEDIA_ROOT = BASE_DIR / "media"

# Aliyun OSS（配置齐全时启用；否则沿用本地 MEDIA_ROOT）
OSS_ACCESS_KEY_ID = os.getenv("OSS_ACCESS_KEY_ID", "")
OSS_ACCESS_KEY_SECRET = os.getenv("OSS_ACCESS_KEY_SECRET", "")
OSS_BUCKET = os.getenv("OSS_BUCKET", "")
OSS_ENDPOINT = os.getenv("OSS_ENDPOINT", "")
OSS_REGION = os.getenv("OSS_REGION", "")
OSS_SIGNED_URL_EXPIRES = int(os.getenv("OSS_SIGNED_URL_EXPIRES", "3600"))
OSS_USE_ACCELERATE = os.getenv("OSS_USE_ACCELERATE", "0") == "1"
# 自定义域名（如 oss.example.com）；配置后签名 URL 走 CNAME，预览可 302 直链
OSS_CUSTOM_DOMAIN = os.getenv("OSS_CUSTOM_DOMAIN", "").strip()
# 预览是否 302 到 OSS：未设置时跟随 OSS_CUSTOM_DOMAIN；显式 0/1 可强制开关
_preview_redirect_raw = os.getenv("OSS_PREVIEW_REDIRECT", "").strip().lower()
if _preview_redirect_raw in ("1", "true", "yes", "on"):
    OSS_PREVIEW_REDIRECT = True
elif _preview_redirect_raw in ("0", "false", "no", "off"):
    OSS_PREVIEW_REDIRECT = False
else:
    OSS_PREVIEW_REDIRECT = bool(OSS_CUSTOM_DOMAIN)

if OSS_ACCESS_KEY_ID and OSS_ACCESS_KEY_SECRET and OSS_BUCKET and OSS_ENDPOINT:
    STORAGES = {
        "default": {
            "BACKEND": "apps.common.oss_storage.AliyunOSSStorage",
        },
        "staticfiles": {
            "BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage",
        },
    }

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# Caddy terminates HTTPS and forwards requests to Django over the internal HTTP network.
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
USE_X_FORWARDED_HOST = True

# 独立开关，不跟随 DEBUG：临时开 DEBUG 排障时不应顺带放开跨域白名单
CORS_ALLOW_ALL_ORIGINS = os.getenv("CORS_ALLOW_ALL_ORIGINS", "0") == "1"
CORS_ALLOWED_ORIGINS = [
    o.strip()
    for o in os.getenv("CORS_ALLOWED_ORIGINS", "http://localhost:3000,http://localhost").split(",")
    if o.strip()
]

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": (
        "apps.bots.authentication.BotTokenAuthentication",
        "apps.accounts.authentication.RevocableJWTAuthentication",
    ),
    "DEFAULT_PERMISSION_CLASSES": ("rest_framework.permissions.IsAuthenticated",),
    "DEFAULT_PAGINATION_CLASS": "apps.common.pagination.StandardPagination",
    "PAGE_SIZE": 20,
    "EXCEPTION_HANDLER": "apps.common.exceptions.custom_exception_handler",
    "DEFAULT_THROTTLE_RATES": {
        "analytics_ingest": os.getenv("ANALYTICS_INGEST_RATE", "240/min"),
        "release_create": os.getenv("RELEASE_CREATE_RATE", "5/hour"),
        "export": os.getenv("EXPORT_RATE", "30/hour"),
    },
}

# 行为分析：服务端只记录慢请求与 5xx；原始事件按保留天数清理，看板读每日汇总
ANALYTICS_SLOW_REQUEST_MS = int(os.getenv("ANALYTICS_SLOW_REQUEST_MS", "1000"))
ANALYTICS_EVENT_RETENTION_DAYS = int(os.getenv("ANALYTICS_EVENT_RETENTION_DAYS", "180"))

SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(hours=8),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=7),
}

# 微信小程序（仅服务端使用 Secret，勿写入前端）
WECHAT_MINI_APPID = os.getenv("WECHAT_MINI_APPID", "")
WECHAT_MINI_SECRET = os.getenv("WECHAT_MINI_SECRET", "")

# 微信小程序订阅消息（模板 ID 在微信公众平台申请后填入 .env）
WECHAT_SUBSCRIBE_TMPL_COMMENT = os.getenv("WECHAT_SUBSCRIBE_TMPL_COMMENT", "")
WECHAT_SUBSCRIBE_TMPL_UPLOAD = os.getenv("WECHAT_SUBSCRIBE_TMPL_UPLOAD", "")
WECHAT_SUBSCRIBE_TMPL_ADVANCE = os.getenv("WECHAT_SUBSCRIBE_TMPL_ADVANCE", "")
WECHAT_SUBSCRIBE_PAGE = os.getenv("WECHAT_SUBSCRIBE_PAGE", "pages/order-detail/index")
WECHAT_SUBSCRIBE_TIMEOUT = int(os.getenv("WECHAT_SUBSCRIBE_TIMEOUT", "10"))

# uniPush 2.0（个推）；仅服务端使用，密钥勿提交仓库
UNIPUSH_ENABLED = os.getenv("UNIPUSH_ENABLED", "0") == "1"
UNIPUSH_APPID = os.getenv("UNIPUSH_APPID", "")
UNIPUSH_APPKEY = os.getenv("UNIPUSH_APPKEY", "")
UNIPUSH_MASTER_SECRET = os.getenv("UNIPUSH_MASTER_SECRET", "")
UNIPUSH_TIMEOUT = int(os.getenv("UNIPUSH_TIMEOUT", "8"))

# Gemini 留言翻译（仅服务端；Key 勿写入前端或提交仓库）
KIMI_API_KEY = os.getenv("KIMI_API_KEY") or os.getenv("MOONSHOT_API_KEY", "")
KIMI_MODEL = os.getenv("KIMI_MODEL") or "kimi-k3"
KIMI_VISION_MODEL = os.getenv("KIMI_VISION_MODEL") or "kimi-k3"
KIMI_BASE_URL = os.getenv("KIMI_BASE_URL") or "https://api.moonshot.cn/v1"
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
# 测试期间清空上面的 AI 密钥，见 apps/common/test_runner.py
TEST_RUNNER = "apps.common.test_runner.NoAiKeyTestRunner"
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.6-flash")
GEMINI_TRANSLATE_TIMEOUT = int(os.getenv("GEMINI_TRANSLATE_TIMEOUT", "30"))
GEMINI_TRANSLATE_MAX_CHARS = int(os.getenv("GEMINI_TRANSLATE_MAX_CHARS", "8000"))
GEMINI_TRANSLATE_RATE_LIMIT = int(os.getenv("GEMINI_TRANSLATE_RATE_LIMIT", "10"))
GEMINI_TRANSLATE_RATE_WINDOW = int(os.getenv("GEMINI_TRANSLATE_RATE_WINDOW", "60"))
GEMINI_TRANSLATE_CACHE_TTL = int(os.getenv("GEMINI_TRANSLATE_CACHE_TTL", "3600"))
# 熔断：连续失败达阈值后进入冷却，避免 Gemini 故障时持续拖慢留言接口
GEMINI_CIRCUIT_FAILURE_THRESHOLD = int(os.getenv("GEMINI_CIRCUIT_FAILURE_THRESHOLD", "3"))
GEMINI_CIRCUIT_COOLDOWN = int(os.getenv("GEMINI_CIRCUIT_COOLDOWN", "60"))
HS_EMBEDDING_MODEL = os.getenv("HS_EMBEDDING_MODEL", "models/gemini-embedding-001")
HS_EMBEDDING_DIM = 768
HS_AI_RATE_LIMIT = int(os.getenv("HS_AI_RATE_LIMIT", "20"))
HS_AI_RATE_WINDOW = int(os.getenv("HS_AI_RATE_WINDOW", "60"))
HS_AI_RECOMMEND_ENABLED = os.getenv("HS_AI_RECOMMEND_ENABLED", "0") == "1"
HS_UPLOAD_MAX_BYTES = 20 * 1024 * 1024

STAGE_MEDIA_SIGNED_MAX_AGE = int(os.getenv("STAGE_MEDIA_SIGNED_MAX_AGE", "3600"))
LARGE_PDF_PREVIEW_BYTES = int(os.getenv("LARGE_PDF_PREVIEW_BYTES", str(5 * 1024 * 1024)))

# 文件夹打包下载上限：超出后拒绝请求或截断归档，避免单个请求长时间占用 worker
FOLDER_ARCHIVE_MAX_FILES = int(os.getenv("FOLDER_ARCHIVE_MAX_FILES", "500"))
FOLDER_ARCHIVE_MAX_BYTES = int(os.getenv("FOLDER_ARCHIVE_MAX_BYTES", str(500 * 1024 * 1024)))

# OSS 对象存在性缓存：命中为真长期有效；为假时较短，便于新上传对象及时被发现
OSS_EXISTS_CACHE_TTL = int(os.getenv("OSS_EXISTS_CACHE_TTL", str(7 * 24 * 3600)))
OSS_EXISTS_MISS_CACHE_TTL = int(os.getenv("OSS_EXISTS_MISS_CACHE_TTL", "3600"))


def _parseIntList(raw: str, default: list[int]) -> list[int]:
    text = (raw or "").strip()
    if not text:
        return list(default)
    values = []
    for part in text.split(","):
        part = part.strip()
        if not part:
            continue
        values.append(int(part))
    return values if values else list(default)


# 订单交期 / 节点日期提醒与看板
REMINDER_ENABLED = os.getenv("REMINDER_ENABLED", "1") == "1"
REMINDER_RUN_AT = os.getenv("REMINDER_RUN_AT", "09:00").strip() or "09:00"
REMINDER_DELIVERY_OFFSETS = _parseIntList(os.getenv("REMINDER_DELIVERY_OFFSETS", "7,3,1,0"), [7, 3, 1, 0])
REMINDER_MILESTONE_OFFSETS = _parseIntList(os.getenv("REMINDER_MILESTONE_OFFSETS", "3,1,0"), [3, 1, 0])
REMINDER_OVERDUE_DAYS = int(os.getenv("REMINDER_OVERDUE_DAYS", "3"))
REMINDER_ATTENTION_AHEAD_DAYS = int(os.getenv("REMINDER_ATTENTION_AHEAD_DAYS", "7"))
REMINDER_ATTENTION_OVERDUE_DAYS = int(os.getenv("REMINDER_ATTENTION_OVERDUE_DAYS", "30"))


LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "root": {"handlers": ["console"], "level": "INFO"},
    "loggers": {
        # 上传前的重名探测必然产生 NoSuchKey，属正常流程，降到 ERROR 避免刷屏
        "oss2": {"handlers": ["console"], "level": "ERROR", "propagate": False},
    },
}

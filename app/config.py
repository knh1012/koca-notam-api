from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "KOCA NOTAM API"
    app_version: str = "0.1.0"
    host: str = "0.0.0.0"
    port: int = 8080

    # Upstream: 국토교통부 AIM 항공고시보 (국내/외 유효 NOTAM)
    koca_base_url: str = "https://aim.koca.go.kr/xNotam"
    koca_search_path: str = "/searchValidNotam.do"
    koca_referer: str = "https://aim.koca.go.kr/xNotam/index.do?type=search2&language=ko_KR"
    koca_timeout_seconds: float = 30.0
    koca_user_agent: str = (
        "Mozilla/5.0 (compatible; koca-notam-api/0.1; +https://github.com/)"
    )

    # IBSheet paging: page size is controlled upstream; we page until done.
    default_page_size_hint: int = 100
    max_pages: int = 50


settings = Settings()
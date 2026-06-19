"""
Central configuration for the MT5 institutional trading system.
All values are loaded from environment variables (.env) with sane defaults.
"""
import os
from dotenv import load_dotenv

load_dotenv()


def _bool(name: str, default: bool) -> bool:
    val = os.getenv(name)
    if val is None:
        return default
    return val.strip().lower() in ("1", "true", "yes", "on")


def _float(name: str, default: float) -> float:
    val = os.getenv(name)
    return float(val) if val is not None else default


def _int(name: str, default: int) -> int:
    val = os.getenv(name)
    return int(val) if val is not None else default


class Settings:
    # ---- OANDA connection (replaces the Windows-only MT5 terminal link) ----
    OANDA_API_KEY: str = os.getenv("OANDA_API_KEY", "")
    OANDA_ACCOUNT_ID: str = os.getenv("OANDA_ACCOUNT_ID", "")
    OANDA_ENVIRONMENT: str = os.getenv("OANDA_ENVIRONMENT", "practice")  # practice | live
    BROKER_RECONNECT_SECONDS: int = _int("BROKER_RECONNECT_SECONDS", 5)

    # ---- Symbol mapping (logical -> OANDA instrument name) ----
    SYMBOL_XAUUSD: str = os.getenv("SYMBOL_XAUUSD", "XAU_USD")
    SYMBOL_GBPJPY: str = os.getenv("SYMBOL_GBPJPY", "GBP_JPY")
    SYMBOL_BTCUSD: str = os.getenv("SYMBOL_BTCUSD", "BTC_USD")
    SYMBOL_ETHUSD: str = os.getenv("SYMBOL_ETHUSD", "ETH_USD")

    LOGICAL_SYMBOLS = ["XAUUSD", "GBPJPY", "BTCUSD", "ETHUSD"]
    FOREX_GOLD_SYMBOLS = ["XAUUSD", "GBPJPY"]  # subject to Asia block + Asia range levels

    # ---- Database ----
    DATABASE_URL: str = os.getenv("DATABASE_URL", "sqlite:///./trading.db")

    # ---- News filter (TradingEconomics) ----
    TRADINGECONOMICS_API_KEY: str = os.getenv("TRADINGECONOMICS_CLIENT", "guest:guest")
    NEWS_FETCH_HOUR_UTC: int = _int("NEWS_FETCH_HOUR_UTC", 0)
    NEWS_FETCH_MINUTE_UTC: int = _int("NEWS_FETCH_MINUTE_UTC", 5)
    NEWS_STALE_HOURS: float = _float("NEWS_STALE_HOURS", 26.0)
    NEWS_LOCKOUT_BEFORE_MIN: int = _int("NEWS_LOCKOUT_BEFORE_MIN", 45)
    NEWS_LOCKOUT_AFTER_MIN: int = _int("NEWS_LOCKOUT_AFTER_MIN", 15)

    # ---- Spread filter ----
    SPREAD_WINDOW_SECONDS: int = _int("SPREAD_WINDOW_SECONDS", 900)
    SPREAD_MIN_SAMPLES: int = _int("SPREAD_MIN_SAMPLES", 300)
    SPREAD_HARD_RATIO: float = _float("SPREAD_HARD_RATIO", 1.5)

    # ---- Rollover ----
    ROLLOVER_HOUR_UTC_DEFAULT: int = _int("ROLLOVER_HOUR_UTC_DEFAULT", 22)
    ROLLOVER_MINUTE_UTC_DEFAULT: int = _int("ROLLOVER_MINUTE_UTC_DEFAULT", 0)
    ROLLOVER_CLOSE_BEFORE_MIN: int = _int("ROLLOVER_CLOSE_BEFORE_MIN", 30)
    ROLLOVER_RESUME_AFTER_MIN: int = _int("ROLLOVER_RESUME_AFTER_MIN", 15)

    # ---- Risk engine ----
    RISK_PCT_PER_TRADE: float = _float("RISK_PCT_PER_TRADE", 0.5)
    DAILY_LOSS_LIMIT_PCT: float = _float("DAILY_LOSS_LIMIT_PCT", 2.0)
    MAX_CONSECUTIVE_LOSSES: int = _int("MAX_CONSECUTIVE_LOSSES", 4)
    MAX_OPEN_POSITIONS_TOTAL: int = _int("MAX_OPEN_POSITIONS_TOTAL", 2)
    MAX_OPEN_POSITIONS_PER_SYMBOL: int = _int("MAX_OPEN_POSITIONS_PER_SYMBOL", 1)

    # ---- Trade management ----
    TRAILING_STOP_ENABLED: bool = _bool("TRAILING_STOP_ENABLED", False)
    TP1_R: float = 1.0
    TP2_R: float = 3.0
    TP3_R: float = 5.0
    TP1_CLOSE_PCT: float = 0.50
    TP2_CLOSE_PCT: float = 0.30
    TP3_CLOSE_PCT: float = 0.20  # remainder

    # ---- Scoring thresholds ----
    SCORE_MIN_GLOBAL: int = 85
    SCORE_MIN_CAP: int = 85
    SCORE_MIN_RAR: int = 88
    SCORE_MIN_BOR: int = 90
    SCORE_MIN_BOR_NEUTRAL: int = 95

    # ---- Misc ----
    ENV: str = os.getenv("ENV", "production")
    LOG_LEVEL: str = os.getenv("LOG_LEVEL", "INFO")
    CORS_ORIGINS = os.getenv("CORS_ORIGINS", "*").split(",")

    def broker_symbol(self, logical: str) -> str:
        mapping = {
            "XAUUSD": self.SYMBOL_XAUUSD,
            "GBPJPY": self.SYMBOL_GBPJPY,
            "BTCUSD": self.SYMBOL_BTCUSD,
            "ETHUSD": self.SYMBOL_ETHUSD,
        }
        return mapping[logical]


settings = Settings()

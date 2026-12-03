from app.core.config import Settings
from app.db.session import build_connect_args


def test_tidb_ssl_auto_detection_for_port_4000(monkeypatch) -> None:
    monkeypatch.setenv("MYSQL_HOST", "gateway01.ap-southeast-1.prod.aws.tidbcloud.com")
    monkeypatch.setenv("MYSQL_PORT", "4000")
    monkeypatch.setenv("MYSQL_DRIVER", "mysqlconnector")
    monkeypatch.delenv("MYSQL_SSL_ENABLED", raising=False)
    monkeypatch.delenv("MYSQL_SSL_CA", raising=False)

    cfg = Settings()
    assert cfg.mysql_ssl_enabled is True
    assert "mysql+mysqlconnector://" in cfg.database_url

    args = build_connect_args(cfg.database_url, cfg)
    assert "ssl_ca" in args
    assert args["ssl_verify_cert"] is True


def test_pymysql_ssl_connect_args(monkeypatch) -> None:
    monkeypatch.setenv("MYSQL_HOST", "gateway01.us-west-2.prod.aws.tidbcloud.com")
    monkeypatch.setenv("MYSQL_PORT", "4000")
    monkeypatch.setenv("MYSQL_DRIVER", "pymysql")
    monkeypatch.setenv("MYSQL_SSL_CA", "/etc/ssl/certs/ca-certificates.crt")

    cfg = Settings()
    args = build_connect_args(cfg.database_url, cfg)
    assert args == {"ssl": {"ca": "/etc/ssl/certs/ca-certificates.crt"}}


def test_local_mysql_ssl_disabled_by_default(monkeypatch) -> None:
    monkeypatch.setenv("MYSQL_HOST", "127.0.0.1")
    monkeypatch.setenv("MYSQL_PORT", "3306")
    monkeypatch.delenv("MYSQL_SSL_ENABLED", raising=False)
    monkeypatch.delenv("MYSQL_SSL_CA", raising=False)

    cfg = Settings()
    assert cfg.mysql_ssl_enabled is False
    assert build_connect_args(cfg.database_url, cfg) == {}

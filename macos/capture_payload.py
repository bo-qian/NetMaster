#!/usr/bin/env python3
"""登录配置入口。可导入本人 Linux 配置，或让 Firefox 管理校园网登录。"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from netmaster_daemon import AUTH, CONFIG, ONLINE, PORTAL, ROOT, exclusive, network, portal_url, read_config

PROFILE = ROOT / "firefox-profile"


def firefox():
    for path in (Path("/Applications"), Path.home() / "Applications"):
        app = path / "Firefox.app/Contents/MacOS/firefox"
        if app.is_file():
            return str(app)
    raise ValueError("未找到 Firefox，请将 Firefox.app 安装在应用程序目录，或导入已有配置")


def open_driver():
    from selenium import webdriver
    from selenium.webdriver.firefox.service import Service
    from selenium.webdriver.common.utils import free_port
    options = webdriver.FirefoxOptions()
    options.binary_location = firefox()
    options.add_argument("-headless")
    options.add_argument("-profile")
    options.add_argument(str(PROFILE))
    driver = ROOT / "geckodriver"
    if not driver.is_file():
        raise ValueError("请在联网时运行 ./install.sh --firefox")
    # 使用现有资料目录时显式传入 Marionette 端口。
    service = Service(str(driver), service_args=["--marionette-port", str(free_port())])
    return webdriver.Firefox(options=options, service=service)


def prepare():
    binary = firefox()
    driver = shutil.which("geckodriver")
    if not driver:
        from selenium.webdriver.common.selenium_manager import SeleniumManager
        driver = SeleniumManager().binary_paths(
            ["--browser", "firefox", "--browser-path", binary, "--avoid-stats"]
        )["driver_path"]
    target = ROOT / "geckodriver"
    if Path(driver).resolve() != target.resolve():
        shutil.copyfile(driver, target)
    target.chmod(0o700)
    print("Firefox 驱动已就绪")


def browser_login():
    """仅在学校门户上提交浏览器已自动填好的登录表单。"""
    if not PROFILE.is_dir():
        return False, "请按 [6] 配置 Firefox"
    try:
        from selenium.webdriver.support.ui import WebDriverWait
        with open_driver() as browser:
            browser.set_page_load_timeout(15)
            browser.get(PORTAL)
            if network() == ONLINE:
                return True, "网络已恢复"
            # 不读取表单值，不访问其他浏览器的用户资料。
            button = WebDriverWait(browser, 10).until(ready_button)
            button.click()
            for delay in (2, 3, 5):
                time.sleep(delay)
                if network() == ONLINE:
                    return True, "网络已恢复"
            return False, "Firefox 登录未恢复网络，请检查门户设置"
    except Exception:
        return False, "Firefox 登录失败，请检查驱动、浏览器自动填充和登录按钮"


def ready_button(browser):
    from selenium.webdriver.common.by import By
    if not portal_url(browser.current_url):
        raise ValueError("不是学校门户")
    if not browser.find_elements(By.CSS_SELECTOR, 'input[type="password"]:autofill'):
        return False
    for element in browser.find_elements(By.CSS_SELECTOR, '#loginLink, #loginBtn, #loginButton, button[type="submit"], input[type="submit"]'):
        if element.is_displayed() and element.is_enabled():
            return element
    return False


def configure_browser():
    binary = firefox()
    if not (ROOT / "geckodriver").is_file():
        raise ValueError("请在联网时运行 ./install.sh --firefox，准备可选依赖")
    state = network()
    if state == ONLINE:
        raise ValueError("当前已联网。请自行在校园网门户下线后再配置，不会自动注销账号")
    if state != AUTH:
        raise ValueError("未确认校园网门户，请先连接学校网络")
    print("请在 Firefox 独立窗口手动登录并选择保存密码，成功后退出该窗口。")
    print("守护将使用此独立资料的自动填充。仅在可信校园网内使用。")
    if input("继续配置？[y/N] ").lower() != "y":
        return None
    PROFILE.mkdir(mode=0o700, exist_ok=True)
    subprocess.run([binary, "-no-remote", "-profile", str(PROFILE), PORTAL],
                   check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if network() != ONLINE:
        raise ValueError("未确认网络恢复，配置文件未更新")
    try:
        previous = read_config()
    except ValueError:
        previous = {}
    return {"mode": "firefox", "check_interval": previous.get("check_interval", 20),
            "max_log_days": previous.get("max_log_days", 7)}


def save(cfg):
    with tempfile.NamedTemporaryFile(dir=ROOT, mode="w", encoding="utf-8", delete=False) as f:
        tmp = Path(f.name)
        json.dump(cfg, f, ensure_ascii=False, indent=2)
        f.write("\n")
    try:
        read_config(tmp)
        os.replace(tmp, CONFIG)
    finally:
        tmp.unlink(missing_ok=True)


def configure():
    choice = input("[1] Firefox 登录  [2] 导入 Linux 配置  [q] 取消\n>>> ").strip()
    if choice == "1":
        cfg = configure_browser()
    elif choice == "2":
        path = Path(input("本人 daemon_config.json 路径：").strip()).expanduser()
        cfg = read_config(path)
        if cfg.get("mode") == "firefox":
            raise ValueError("请选择包含登录信息的 Linux 配置")
        print("将保存到当前用户私有目录，文件内容未加密。")
    else:
        return
    if cfg and input("确认替换当前配置文件？[y/N] ").lower() == "y":
        save(cfg)
        print("已保存。请按 [5] 测试登录，守护已启动时按 [3] 重新加载间隔。")


if __name__ == "__main__":
    os.umask(0o077)
    try:
        with exclusive():
            if sys.argv[1:] == ["--prepare"]:
                prepare()
            else:
                configure()
    except (KeyboardInterrupt, EOFError):
        sys.exit("已取消")
    except ValueError as error:
        sys.exit(str(error))
    except Exception:
        sys.exit("配置失败，请检查 Firefox、网络连接和文件权限")

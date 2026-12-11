#!/usr/bin/env python
"""Django's command-line utility for administrative tasks."""
import os
import sys


def _load_container_env():
    """در محیط کرون‌جاب سرور (مثل چابکان)، متغیرهای محیطی PID 1 را در صورت نبودن بارگذاری می‌کند."""
    if os.name != 'posix' or not os.path.exists('/proc/1/environ'):
        return
    try:
        with open('/proc/1/environ', 'rb') as f:
            for entry in f.read().split(b'\x00'):
                if b'=' in entry:
                    k, v = entry.split(b'=', 1)
                    key = k.decode('utf-8', errors='ignore')
                    val = v.decode('utf-8', errors='ignore')
                    if key and key not in os.environ:
                        os.environ[key] = val
    except Exception:
        pass


def main():
    """Run administrative tasks."""
    _load_container_env()
    os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'WinJob.settings')
    try:
        from django.core.management import execute_from_command_line
    except ImportError as exc:
        raise ImportError(
            "Couldn't import Django. Are you sure it's installed and "
            "available on your PYTHONPATH environment variable? Did you "
            "forget to activate a virtual environment?"
        ) from exc
    execute_from_command_line(sys.argv)


if __name__ == '__main__':
    main()

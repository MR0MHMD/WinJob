from importlib import import_module

# رجیستری مرکزی پلاگین‌های وین ایجنت:
# برای اضافه کردن هر ایجنت جدید در آینده، فقط یک پوشه زیر product/agent/agents/
# بسازید و کلید آن را در این دیکشنری ثبت کنید.
AGENT_PLUGINS = {
    'zire_derakhtan': 'product.agent.agents.zire_derakhtan.views',
    'revayat_meydan': 'product.agent.agents.revayat_meydan.views',
}


def get_plugin_views(agent_key: str):
    module_path = AGENT_PLUGINS.get(agent_key)
    if not module_path:
        raise KeyError(f"پلاگین ایجنت '{agent_key}' در رجیستری ثبت نشده است.")
    return import_module(module_path)

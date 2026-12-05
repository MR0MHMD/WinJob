from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.http import Http404
from django.shortcuts import redirect, render

from .permissions import get_accessible_agents, get_agent_for_request, is_agent_super_admin
from .registry import get_plugin_views


@login_required
def agent_hub(request):
    agents = list(get_accessible_agents(request.user))
    is_super = is_agent_super_admin(request.user)

    if not agents and not is_super:
        raise PermissionDenied('شما به هیچ ایجنت اختصاصی دسترسی ندارید.')

    if len(agents) == 1 and not is_super and request.GET.get('hub') != '1':
        return redirect(agents[0].get_absolute_url())

    context = {
        'agents': agents,
        'accessible_agents': agents,
        'is_agent_super_admin': is_super,
        'noindex': True,
    }
    return render(request, 'product/agent/hub.html', context)


@login_required
def dispatch_agent_dashboard(request, slug):
    agent, can_manage = get_agent_for_request(request, slug, require_manage=False)
    try:
        plugin = get_plugin_views(agent.agent_key)
    except KeyError as exc:
        raise Http404(str(exc)) from exc
    return plugin.dashboard_view(request, agent=agent, can_manage=can_manage)


@login_required
def dispatch_agent_memories_api(request, slug):
    agent, can_manage = get_agent_for_request(request, slug, require_manage=False)
    plugin = get_plugin_views(agent.agent_key)
    return plugin.memories_api_view(request, agent=agent, can_manage=can_manage)


@login_required
def dispatch_agent_memory_detail(request, slug, tracking_code):
    agent, can_manage = get_agent_for_request(request, slug, require_manage=False)
    plugin = get_plugin_views(agent.agent_key)
    return plugin.memory_detail_view(request, agent=agent, can_manage=can_manage, tracking_code=tracking_code)


@login_required
def dispatch_agent_users(request, slug):
    agent, can_manage = get_agent_for_request(request, slug, require_manage=False)
    plugin = get_plugin_views(agent.agent_key)
    return plugin.users_list_view(request, agent=agent, can_manage=can_manage)


@login_required
def dispatch_agent_review(request, slug):
    agent, can_manage = get_agent_for_request(request, slug, require_manage=True)
    plugin = get_plugin_views(agent.agent_key)
    return plugin.review_action_view(request, agent=agent, can_manage=can_manage)


@login_required
def dispatch_agent_delete(request, slug):
    agent, can_manage = get_agent_for_request(request, slug, require_manage=True)
    plugin = get_plugin_views(agent.agent_key)
    return plugin.delete_action_view(request, agent=agent, can_manage=can_manage)


@login_required
def dispatch_agent_media(request, slug):
    agent, can_manage = get_agent_for_request(request, slug, require_manage=False)
    plugin = get_plugin_views(agent.agent_key)
    return plugin.media_proxy_view(request, agent=agent, can_manage=can_manage)


@login_required
def dispatch_agent_export_excel(request, slug):
    agent, can_manage = get_agent_for_request(request, slug, require_manage=False)
    plugin = get_plugin_views(agent.agent_key)
    return plugin.export_excel_view(request, agent=agent, can_manage=can_manage)

from django.urls import path
from . import views

app_name = 'agent'

urlpatterns = [
    path('', views.agent_hub, name='hub'),
    path('<slug:slug>/', views.dispatch_agent_dashboard, name='detail'),
    path('<slug:slug>/api/memories/', views.dispatch_agent_memories_api, name='memories_api'),
    path('<slug:slug>/memory/<str:tracking_code>/', views.dispatch_agent_memory_detail, name='memory_detail'),
    path('<slug:slug>/users/', views.dispatch_agent_users, name='users'),
    path('<slug:slug>/export/excel/', views.dispatch_agent_export_excel, name='export_excel'),
    path('<slug:slug>/review/', views.dispatch_agent_review, name='review'),
    path('<slug:slug>/delete/', views.dispatch_agent_delete, name='delete'),
    path('<slug:slug>/media/', views.dispatch_agent_media, name='media'),
]

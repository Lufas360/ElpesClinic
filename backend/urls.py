from django.contrib import admin
from django.urls import path
from api import views

urlpatterns = [
    path('admin/', admin.site.urls),
    path('api/leads', views.criar_lead),
    path('api/calendar', views.listar_marcacoes),
]
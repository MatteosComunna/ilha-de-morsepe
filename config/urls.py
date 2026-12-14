from django.contrib import admin
from django.urls import path, include

urlpatterns = [
    path('admin/', admin.site.urls),
    path('comunidade/', include('comunidade.urls')),
    path('contas/', include('contas.urls')),
    path('', include('inicio.urls')),
]

from django.urls import path

from . import views

app_name = 'contas'

urlpatterns = [
    path('', views.area_membro, name='inicio'),
    path('cadastro/', views.cadastro, name='cadastro'),
    path('entrar/', views.MembroLoginView.as_view(), name='login'),
    path('sair/', views.MembroLogoutView.as_view(), name='logout'),
    path('perfil/', views.perfil, name='perfil'),
    path('leitura/<int:capitulo_id>/abrir/', views.iniciar_leitura, name='iniciar_leitura'),
    path('leitura/<int:capitulo_id>/progresso/', views.salvar_progresso, name='salvar_progresso'),
    path('favoritos/<int:capitulo_id>/alternar/', views.alternar_favorito, name='alternar_favorito'),
    path('favoritos/<int:capitulo_id>/remover/', views.remover_favorito, name='remover_favorito'),
]

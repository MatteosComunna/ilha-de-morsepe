from django.urls import path

from . import views

app_name = 'comunidade'

urlpatterns = [
    path('', views.feed, name='feed'),
    path('atividades/', views.atividades, name='atividades'),
    path(
        'perfil/<str:username>/editar/',
        views.editar_perfil,
        name='editar_perfil',
    ),
    path(
        'perfil/<str:username>/imagem/<str:tipo>/',
        views.imagem_perfil,
        name='imagem_perfil',
    ),
    path(
        'perfil/<str:username>/',
        views.perfil_publico,
        name='perfil_publico',
    ),
    path(
        'seguir/<str:username>/',
        views.alternar_seguimento,
        name='alternar_seguimento',
    ),
    path(
        'publicacoes/<int:publicacao_id>/curtir/',
        views.alternar_curtida,
        name='alternar_curtida',
    ),
    path(
        'publicacoes/<int:publicacao_id>/comentar/',
        views.adicionar_comentario,
        name='adicionar_comentario',
    ),
    path(
        'publicacoes/<int:publicacao_id>/excluir/',
        views.excluir_publicacao,
        name='excluir_publicacao',
    ),
    path(
        'comentarios/<int:comentario_id>/excluir/',
        views.excluir_comentario,
        name='excluir_comentario',
    ),
]

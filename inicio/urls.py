from django.urls import path
from . import views

urlpatterns = [
    path('apoie/', views.apoie, name='apoie'),
    path(
        'galeria/<int:pk>/imagem/',
        views.imagem_galeria,
        name='imagem_galeria',
    ),
    path(
        'universo/entidades/<int:pk>/imagem/',
        views.imagem_entidade,
        name='imagem_entidade',
    ),
    path(
        'universo/personagens/<int:pk>/imagem/',
        views.imagem_personagem,
        name='imagem_personagem',
    ),
    path(
        'universo/localidades/<int:pk>/imagem/',
        views.imagem_localidade,
        name='imagem_localidade',
    ),
    path(
        'private-files/<path:name>',
        views.arquivo_privado_admin,
        name='arquivo_privado_admin',
    ),
    path('', views.home, name='home'),
]

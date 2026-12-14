from datetime import timedelta
from io import BytesIO
import uuid

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import IntegrityError, transaction
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone
from PIL import Image

from contas.models import PerfilMembro
from inicio.models import CategoriaUniverso, RegistroUniverso

from .models import Comentario, Curtida, Publicacao, Seguimento


User = get_user_model()


class ComunidadeTests(TestCase):
    def setUp(self):
        self.usuario = User.objects.create_user(
            username='leitora-comunidade',
            password='Senha-Segura-2026!',
        )
        self.outro = User.objects.create_user(
            username='outro-leitor',
            password='Senha-Segura-2026!',
        )
        self.url = reverse('comunidade:feed')

    def test_visitantes_visualizam_publicacoes_sem_formulario_de_envio(self):
        Publicacao.objects.create(
            autor=self.usuario,
            conteudo='Publicação visível a todos.',
        )

        resposta = self.client.get(self.url)

        self.assertEqual(resposta.status_code, 200)
        self.assertContains(resposta, 'Publicação visível a todos.')
        self.assertContains(resposta, 'ENTRAR')
        self.assertNotContains(resposta, 'name="conteudo"')

    def test_voltar_ao_site_aparece_no_feed_e_nao_nas_paginas_internas(self):
        resposta_feed = self.client.get(self.url)

        self.assertContains(resposta_feed, 'VOLTAR AO SITE')
        self.assertContains(resposta_feed, f'href="{reverse("home")}"')

        self.client.force_login(self.usuario)
        resposta_atividades = self.client.get(reverse('comunidade:atividades'))
        self.assertNotContains(resposta_atividades, 'VOLTAR AO SITE')

        self.client.logout()
        resposta_perfil = self.client.get(
            reverse('comunidade:perfil_publico', args=(self.usuario.username,)),
        )
        self.assertNotContains(resposta_perfil, 'VOLTAR AO SITE')

    def test_feed_exibe_autor_nome_publico_usuario_e_data(self):
        PerfilMembro.objects.filter(usuario=self.usuario).update(
            nome_publico='Leitora da Ilha',
        )
        publicacao = Publicacao.objects.create(
            autor=self.usuario,
            conteudo='Texto da publicação.',
        )

        resposta = self.client.get(self.url)

        self.assertContains(resposta, 'Leitora da Ilha')
        self.assertContains(resposta, '@leitora-comunidade')
        self.assertContains(resposta, publicacao.criado_em.strftime('%d/%m/%Y'))
        self.assertContains(resposta, 'Texto da publicação.')

    def test_identidade_de_criador_aparece_em_publicacao_comentario_resposta_e_perfil(self):
        PerfilMembro.objects.filter(usuario=self.usuario).update(
            is_criador=True,
            nome_publico='Nome público alternativo',
        )
        publicacao = Publicacao.objects.create(
            autor=self.usuario,
            conteudo='Publicação de criador.',
        )
        comentario = Comentario.objects.create(
            autor=self.usuario,
            publicacao=publicacao,
            conteudo='Comentário de criador.',
        )
        Comentario.objects.create(
            autor=self.usuario,
            publicacao=publicacao,
            resposta_a=comentario,
            conteudo='Resposta de criador.',
        )

        feed = self.client.get(self.url)
        perfil = self.client.get(
            reverse('comunidade:perfil_publico', args=(self.usuario.username,)),
        )

        self.assertContains(feed, 'MattinMors')
        self.assertContains(feed, 'Criador da obra')
        self.assertContains(feed, 'Autor')
        self.assertContains(feed, 'comunidade-publicacao--criador')
        self.assertEqual(feed.content.count(b'comunidade-comentario--criador'), 2)
        self.assertNotContains(feed, 'Nome público alternativo')
        self.assertContains(perfil, 'MattinMors')
        self.assertContains(perfil, 'Criador da obra')
        self.assertContains(perfil, 'Autor')
        self.assertContains(perfil, 'comunidade-perfil-cabecalho--criador')

    def test_identidade_especial_depende_do_atributo_e_nao_do_nome(self):
        PerfilMembro.objects.filter(usuario=self.outro).update(
            nome_publico='MattinMors',
        )
        Publicacao.objects.create(
            autor=self.outro,
            conteudo='Publicação de outro membro.',
        )

        resposta = self.client.get(self.url)

        self.assertContains(resposta, 'MattinMors')
        self.assertNotContains(resposta, 'comunidade-publicacao--criador')
        self.assertNotContains(resposta, 'Criador da obra')

    def test_edicao_publica_nao_permite_conceder_identidade_de_criador(self):
        self.client.force_login(self.usuario)
        resposta = self.client.post(
            reverse('comunidade:editar_perfil', args=(self.usuario.username,)),
            {
                'nome_publico': '',
                'biografia': '',
                'foto_perfil': '',
                'imagem_capa': '',
                'personagem_favorito': '',
                'localidade_favorita': '',
                'entidade_favorita': '',
                'is_criador': 'on',
            },
        )

        self.usuario.perfil_membro.refresh_from_db()
        self.assertEqual(resposta.status_code, 302)
        self.assertFalse(self.usuario.perfil_membro.is_criador)

    def test_feed_ordena_publicacoes_da_mais_recente_para_a_mais_antiga(self):
        antiga = Publicacao.objects.create(
            autor=self.usuario,
            conteudo='Publicação mais antiga.',
        )
        recente = Publicacao.objects.create(
            autor=self.usuario,
            conteudo='Publicação mais recente.',
        )
        antiga.criado_em = timezone.now() - timedelta(days=1)
        antiga.save(update_fields=('criado_em',))

        resposta = self.client.get(self.url + '?aba=recentes')

        posicao_recente = resposta.content.index(b'Publica\xc3\xa7\xc3\xa3o mais recente.')
        posicao_antiga = resposta.content.index(b'Publica\xc3\xa7\xc3\xa3o mais antiga.')
        self.assertLess(posicao_recente, posicao_antiga)
        self.assertNotEqual(antiga.pk, recente.pk)

    def test_feed_pagina_publicacoes(self):
        Publicacao.objects.bulk_create([
            Publicacao(autor=self.usuario, conteudo=f'Publicação {indice}.')
            for indice in range(16)
        ])

        primeira = self.client.get(self.url + '?aba=recentes')
        segunda = self.client.get(self.url + '?aba=recentes&page=2')

        self.assertEqual(len(primeira.context['publicacoes']), 15)
        self.assertEqual(len(segunda.context['publicacoes']), 1)
        self.assertContains(segunda, 'Publicações anteriores', status_code=200)

    def test_visitante_nao_consegue_criar_publicacao(self):
        resposta = self.client.post(self.url, {'conteudo': 'Tentativa anônima.'})

        self.assertEqual(resposta.status_code, 302)
        self.assertIn(reverse('contas:login'), resposta['Location'])
        self.assertFalse(Publicacao.objects.exists())

    def test_usuario_autenticado_cria_publicacao_associada_a_propria_conta(self):
        self.client.force_login(self.usuario)

        resposta = self.client.post(self.url, {
            'conteudo': 'Minha publicação.',
            'autor': self.outro.pk,
        })

        publicacao = Publicacao.objects.get()
        self.assertRedirects(resposta, self.url)
        self.assertEqual(publicacao.autor, self.usuario)
        self.assertEqual(publicacao.conteudo, 'Minha publicação.')

    def test_publicacao_em_branco_e_rejeitada(self):
        self.client.force_login(self.usuario)

        resposta = self.client.post(self.url, {'conteudo': '   '})

        self.assertEqual(resposta.status_code, 200)
        self.assertFalse(Publicacao.objects.exists())
        self.assertContains(resposta, 'Escreva algo antes de publicar.')

    def test_conteudo_textual_e_escapado_no_html(self):
        self.client.force_login(self.usuario)
        self.client.post(self.url, {'conteudo': '<script>alert(1)</script>'})

        resposta = self.client.get(self.url)

        self.assertNotContains(resposta, '<script>alert(1)</script>')
        self.assertContains(resposta, '&lt;script&gt;alert(1)&lt;/script&gt;')

    def test_post_requer_token_csrf(self):
        cliente = Client(enforce_csrf_checks=True)
        cliente.force_login(self.usuario)

        resposta = cliente.post(self.url, {'conteudo': 'Sem token.'})

        self.assertEqual(resposta.status_code, 403)
        self.assertFalse(Publicacao.objects.exists())

    def test_seguindo_exibe_somente_publicacoes_das_contas_seguidas(self):
        seguida = Publicacao.objects.create(autor=self.outro, conteudo='Da conta seguida.')
        nao_seguida = User.objects.create_user(username='conta-nao-seguida')
        Publicacao.objects.create(autor=nao_seguida, conteudo='De outra conta.')
        Seguimento.objects.create(seguidor=self.usuario, seguido=self.outro)
        self.client.force_login(self.usuario)

        resposta = self.client.get(self.url + '?aba=seguindo')

        self.assertContains(resposta, seguida.conteudo)
        self.assertNotContains(resposta, 'De outra conta.')

    def test_seguimento_pode_ser_ativado_e_desativado_sem_duplicidade(self):
        self.client.force_login(self.usuario)
        url = reverse('comunidade:alternar_seguimento', args=(self.outro.username,))

        self.client.post(url, {'next': self.url})
        self.client.post(url, {'next': self.url})
        self.client.post(url, {'next': self.url})

        self.assertEqual(
            Seguimento.objects.filter(seguidor=self.usuario, seguido=self.outro).count(),
            1,
        )
        self.client.post(url, {'next': self.url})
        self.assertFalse(Seguimento.objects.filter(seguidor=self.usuario).exists())

    def test_visitante_nao_pode_seguir_ou_ver_aba_seguindo(self):
        resposta_feed = self.client.get(self.url + '?aba=seguindo')
        resposta_acao = self.client.post(
            reverse('comunidade:alternar_seguimento', args=(self.outro.username,)),
            {'next': self.url},
        )

        self.assertEqual(resposta_feed.status_code, 200)
        self.assertContains(resposta_feed, 'Entre na sua conta')
        self.assertEqual(resposta_acao.status_code, 302)
        self.assertIn(reverse('contas:login'), resposta_acao['Location'])
        self.assertFalse(Seguimento.objects.exists())

    def test_para_voce_prioriza_publicacoes_com_mais_interacoes(self):
        recente = Publicacao.objects.create(autor=self.usuario, conteudo='Mais recente.')
        popular = Publicacao.objects.create(autor=self.outro, conteudo='Mais relevante.')
        antiga = Publicacao.objects.create(autor=self.usuario, conteudo='Mais antiga.')
        antiga.criado_em = timezone.now() - timedelta(days=3)
        antiga.save(update_fields=('criado_em',))
        Curtida.objects.create(usuario=self.usuario, publicacao=popular)
        Comentario.objects.create(
            autor=self.usuario,
            publicacao=popular,
            conteudo='Interação relevante.',
        )

        resposta = self.client.get(self.url + '?aba=para-voce')
        posicao_popular = resposta.content.index(b'Mais relevante.')
        posicao_recente = resposta.content.index(b'Mais recente.')
        self.assertLess(posicao_popular, posicao_recente)

    def test_curti_publicacao_e_possivel_remover_sem_criar_registros_duplicados(self):
        publicacao = Publicacao.objects.create(autor=self.outro, conteudo='Uma publicação.')
        self.client.force_login(self.usuario)
        url = reverse('comunidade:alternar_curtida', args=(publicacao.pk,))

        self.client.post(url, {'next': self.url})
        self.assertEqual(Curtida.objects.filter(publicacao=publicacao).count(), 1)
        self.client.post(url, {'next': self.url})
        self.assertEqual(Curtida.objects.filter(publicacao=publicacao).count(), 0)

        Curtida.objects.create(usuario=self.usuario, publicacao=publicacao)
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Curtida.objects.create(usuario=self.usuario, publicacao=publicacao)

    def test_visitante_nao_pode_curtir_ou_comentar(self):
        publicacao = Publicacao.objects.create(autor=self.outro, conteudo='Uma publicação.')
        curtir = self.client.post(
            reverse('comunidade:alternar_curtida', args=(publicacao.pk,)),
            {'next': self.url},
        )
        comentar = self.client.post(
            reverse('comunidade:adicionar_comentario', args=(publicacao.pk,)),
            {'conteudo': 'Comentário anônimo.', 'next': self.url},
        )

        self.assertEqual(curtir.status_code, 302)
        self.assertEqual(comentar.status_code, 302)
        self.assertFalse(Curtida.objects.exists())
        self.assertFalse(Comentario.objects.exists())

    def test_comentario_e_resposta_aninhada_sao_exibidos(self):
        publicacao = Publicacao.objects.create(autor=self.outro, conteudo='Publicação.')
        self.client.force_login(self.usuario)
        url = reverse('comunidade:adicionar_comentario', args=(publicacao.pk,))
        self.client.post(url, {'conteudo': 'Comentário inicial.', 'next': self.url})
        comentario = Comentario.objects.get()
        self.client.post(url, {
            'conteudo': 'Resposta ao comentário.',
            'resposta_a': comentario.pk,
            'next': self.url,
        })
        resposta = Comentario.objects.get(conteudo='Resposta ao comentário.')
        self.client.post(url, {
            'conteudo': 'Resposta aninhada.',
            'resposta_a': resposta.pk,
            'next': self.url,
        })

        resposta_feed = self.client.get(self.url)

        self.assertContains(resposta_feed, 'Comentário inicial.')
        self.assertContains(resposta_feed, 'Resposta ao comentário.')
        self.assertContains(resposta_feed, 'Resposta aninhada.')
        self.assertContains(resposta_feed, '@leitora-comunidade')
        self.assertEqual(Comentario.objects.get(conteudo='Resposta aninhada.').resposta_a, resposta)

    def test_texto_igual_e_permitido_com_nova_chave_e_reenvio_da_mesma_chave_e_ignorado(self):
        publicacao = Publicacao.objects.create(autor=self.outro, conteudo='Publicação.')
        self.client.force_login(self.usuario)
        url = reverse('comunidade:adicionar_comentario', args=(publicacao.pk,))
        chave = uuid.uuid4()

        self.client.post(url, {
            'conteudo': 'Comentário repetido.',
            'chave_envio': chave,
            'next': self.url,
        })
        self.client.post(url, {
            'conteudo': 'Comentário repetido.',
            'chave_envio': uuid.uuid4(),
            'next': self.url,
        })
        self.client.post(url, {
            'conteudo': 'Comentário repetido.',
            'chave_envio': chave,
            'next': self.url,
        })

        self.assertEqual(
            Comentario.objects.filter(
                autor=self.usuario,
                publicacao=publicacao,
                conteudo='Comentário repetido.',
            ).count(),
            2,
        )

    def test_paginacao_de_comentarios_nao_carrega_a_lista_inteira(self):
        publicacao = Publicacao.objects.create(autor=self.outro, conteudo='Publicação.')
        for indice in range(11):
            Comentario.objects.create(
                autor=self.usuario,
                publicacao=publicacao,
                conteudo=f'Comentário {indice}.',
            )

        primeira = self.client.get(self.url)
        segunda = self.client.get(self.url + f'?comentarios_{publicacao.pk}=2')

        self.assertEqual(
            len(primeira.context['publicacoes'][0].comentarios_page.object_list),
            10,
        )
        self.assertEqual(
            len(segunda.context['publicacoes'][0].comentarios_page.object_list),
            1,
        )

    def test_resposta_a_comentario_de_outra_publicacao_e_rejeitada_no_modelo_e_no_banco(self):
        publicacao = Publicacao.objects.create(autor=self.outro, conteudo='Publicação.')
        outra_publicacao = Publicacao.objects.create(autor=self.outro, conteudo='Outra.')
        comentario_pai = Comentario.objects.create(
            autor=self.outro,
            publicacao=outra_publicacao,
            conteudo='Comentário em outra publicação.',
        )
        with self.assertRaises(ValidationError):
            Comentario(
                autor=self.usuario,
                publicacao=publicacao,
                resposta_a=comentario_pai,
                conteudo='Resposta inválida pelo modelo.',
            ).save()

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Comentario.objects.bulk_create([Comentario(
                    autor=self.usuario,
                    publicacao=publicacao,
                    resposta_a=comentario_pai,
                    conteudo='Resposta inválida via bulk create.',
                    chave_duplicidade=Comentario.calcular_chave_duplicidade(
                        'Resposta inválida via bulk create.',
                    ),
                )])

        self.client.force_login(self.usuario)
        url = reverse('comunidade:adicionar_comentario', args=(publicacao.pk,))
        self.client.post(url, {
            'conteudo': 'Resposta inválida.',
            'resposta_a': comentario_pai.pk,
            'next': self.url,
        })

        self.assertFalse(Comentario.objects.filter(conteudo='Resposta inválida.').exists())

    def test_atividades_incluem_novo_seguidor_e_sao_paginadas(self):
        seguidores = [
            User(username=f'seguidor-{indice}')
            for indice in range(26)
        ]
        User.objects.bulk_create(seguidores)
        PerfilMembro.objects.bulk_create([
            PerfilMembro(usuario=seguidor)
            for seguidor in User.objects.filter(username__startswith='seguidor-')
        ])
        Seguimento.objects.bulk_create([
            Seguimento(seguidor=seguidor, seguido=self.usuario)
            for seguidor in User.objects.filter(username__startswith='seguidor-')
        ])
        self.client.force_login(self.usuario)

        primeira = self.client.get(reverse('comunidade:atividades'))
        segunda = self.client.get(reverse('comunidade:atividades') + '?page=2')

        self.assertEqual(len(primeira.context['itens']), 25)
        self.assertEqual(len(segunda.context['itens']), 1)
        self.assertContains(primeira, 'começou a seguir você.')

    def test_usuario_pode_excluir_apenas_comentario_proprio(self):
        comentario_proprio = Comentario.objects.create(
            autor=self.usuario,
            publicacao=Publicacao.objects.create(autor=self.outro, conteudo='Publicação.'),
            conteudo='Meu comentário.',
        )
        comentario_alheio = Comentario.objects.create(
            autor=self.outro,
            publicacao=comentario_proprio.publicacao,
            conteudo='Comentário de outra pessoa.',
        )
        self.client.force_login(self.usuario)

        propria = self.client.post(
            reverse('comunidade:excluir_comentario', args=(comentario_proprio.pk,)),
            {'next': self.url},
        )
        alheia = self.client.post(
            reverse('comunidade:excluir_comentario', args=(comentario_alheio.pk,)),
            {'next': self.url},
        )

        self.assertEqual(propria.status_code, 302)
        self.assertFalse(Comentario.objects.filter(pk=comentario_proprio.pk).exists())
        self.assertEqual(alheia.status_code, 403)
        self.assertTrue(Comentario.objects.filter(pk=comentario_alheio.pk).exists())

    def test_usuario_pode_excluir_apenas_publicacao_propria(self):
        propria = Publicacao.objects.create(autor=self.usuario, conteudo='Minha publicação.')
        alheia = Publicacao.objects.create(autor=self.outro, conteudo='Publicação alheia.')
        self.client.force_login(self.usuario)

        resposta_propria = self.client.post(
            reverse('comunidade:excluir_publicacao', args=(propria.pk,)),
            {'next': self.url},
        )
        resposta_alheia = self.client.post(
            reverse('comunidade:excluir_publicacao', args=(alheia.pk,)),
            {'next': self.url},
        )

        self.assertEqual(resposta_propria.status_code, 302)
        self.assertFalse(Publicacao.objects.filter(pk=propria.pk).exists())
        self.assertEqual(resposta_alheia.status_code, 403)
        self.assertTrue(Publicacao.objects.filter(pk=alheia.pk).exists())

    def _registro(self, categoria_slug, nome, **kwargs):
        categoria, _ = CategoriaUniverso.objects.get_or_create(
            slug=categoria_slug,
            defaults={'titulo': categoria_slug.title(), 'descricao': ''},
        )
        nivel_acesso = kwargs.pop(
            'nivel_acesso',
            RegistroUniverso.NivelAcesso.DISPONIVEL,
        )
        return RegistroUniverso.objects.create(
            categoria=categoria,
            nome=nome,
            publicado=True,
            nivel_acesso=nivel_acesso,
            **kwargs,
        )

    def test_perfil_publico_mostra_dados_contagens_e_publicacoes(self):
        Seguimento.objects.create(seguidor=self.outro, seguido=self.usuario)
        Seguimento.objects.create(seguidor=self.usuario, seguido=self.outro)
        Publicacao.objects.create(autor=self.usuario, conteudo='Publicação do perfil.')
        PerfilMembro.objects.filter(usuario=self.usuario).update(
            nome_publico='Nome público',
            biografia='Uma biografia.',
        )

        resposta = self.client.get(
            reverse('comunidade:perfil_publico', args=(self.usuario.username,)),
        )

        self.assertContains(resposta, 'Nome público')
        self.assertContains(resposta, '@leitora-comunidade')
        self.assertContains(resposta, 'Uma biografia.')
        self.assertContains(resposta, 'Na comunidade desde')
        self.assertEqual(resposta.context['seguidores'], 1)
        self.assertEqual(resposta.context['seguindo'], 1)
        self.assertContains(resposta, 'Publicação do perfil.')

    def test_proprietario_edita_perfil_e_referencias_publicas_do_catalogo(self):
        personagem = self._registro(
            'personagens',
            'Personagem oficial',
            ficha_disponivel=True,
        )
        self.client.force_login(self.usuario)
        url = reverse('comunidade:editar_perfil', args=(self.usuario.username,))

        resposta = self.client.post(url, {
            'nome_publico': 'Nome atualizado',
            'biografia': 'Nova biografia.',
            'personagem_favorito': personagem.pk,
            'localidade_favorita': '',
            'entidade_favorita': '',
        })

        self.assertRedirects(
            resposta,
            reverse('comunidade:perfil_publico', args=(self.usuario.username,)),
        )
        self.usuario.perfil_membro.refresh_from_db()
        self.assertEqual(self.usuario.perfil_membro.nome_publico, 'Nome atualizado')
        self.assertEqual(self.usuario.perfil_membro.biografia, 'Nova biografia.')
        self.assertEqual(self.usuario.perfil_membro.personagem_favorito, personagem)

    def test_opcoes_de_favoritos_nao_expoem_registro_restrito(self):
        personagem_restrito = self._registro(
            'personagens',
            'Identidade reservada',
            nivel_acesso=RegistroUniverso.NivelAcesso.RESTRITO,
            ficha_disponivel=True,
        )
        self.client.force_login(self.usuario)

        resposta = self.client.get(
            reverse('comunidade:editar_perfil', args=(self.usuario.username,)),
        )

        self.assertNotContains(resposta, 'Identidade reservada')
        resposta_post = self.client.post(
            reverse('comunidade:editar_perfil', args=(self.usuario.username,)),
            {
                'nome_publico': '',
                'biografia': '',
                'personagem_favorito': personagem_restrito.pk,
                'localidade_favorita': '',
                'entidade_favorita': '',
            },
        )
        self.assertEqual(resposta_post.status_code, 200)
        self.assertIsNone(self.usuario.perfil_membro.personagem_favorito)

    def test_usuario_nao_pode_editar_perfil_de_outra_pessoa(self):
        self.client.force_login(self.usuario)

        resposta = self.client.post(
            reverse('comunidade:editar_perfil', args=(self.outro.username,)),
            {'nome_publico': 'Tentativa de alteração'},
        )

        self.assertEqual(resposta.status_code, 403)
        self.assertEqual(self.outro.perfil_membro.nome_publico, '')

    def test_edicao_salva_imagens_em_armazenamento_e_rotas_servem_perfil_publico(self):
        conteudo = BytesIO()
        Image.new('RGB', (2, 2), color=(110, 40, 45)).save(conteudo, format='PNG')
        imagem_png = conteudo.getvalue()
        self.client.force_login(self.usuario)
        url_edicao = reverse('comunidade:editar_perfil', args=(self.usuario.username,))

        resposta = self.client.post(url_edicao, {
            'nome_publico': 'Perfil com imagem',
            'biografia': '',
            'personagem_favorito': '',
            'localidade_favorita': '',
            'entidade_favorita': '',
            'foto_perfil': SimpleUploadedFile(
                'foto-revisao.png',
                imagem_png,
                content_type='image/png',
            ),
            'imagem_capa': SimpleUploadedFile(
                'capa-revisao.png',
                imagem_png,
                content_type='image/png',
            ),
        })

        self.assertEqual(resposta.status_code, 302)
        self.usuario.perfil_membro.refresh_from_db()
        self.addCleanup(self.usuario.perfil_membro.foto_perfil.delete, save=False)
        self.addCleanup(self.usuario.perfil_membro.imagem_capa.delete, save=False)
        self.client.logout()
        for tipo in ('foto', 'capa'):
            resposta_imagem = self.client.get(
                reverse(
                    'comunidade:imagem_perfil',
                    args=(self.usuario.username, tipo),
                ),
            )
            self.assertEqual(resposta_imagem.status_code, 200)
            self.assertEqual(resposta_imagem['Content-Type'], 'image/png')
            resposta_imagem.close()

    def test_edicao_rejeita_imagem_com_dimensoes_excessivas(self):
        conteudo = BytesIO()
        Image.new('RGB', (8193, 1), color=(110, 40, 45)).save(conteudo, format='PNG')
        self.client.force_login(self.usuario)

        resposta = self.client.post(
            reverse('comunidade:editar_perfil', args=(self.usuario.username,)),
            {
                'nome_publico': '',
                'biografia': '',
                'personagem_favorito': '',
                'localidade_favorita': '',
                'entidade_favorita': '',
                'foto_perfil': SimpleUploadedFile(
                    'dimensoes-excessivas.png',
                    conteudo.getvalue(),
                    content_type='image/png',
                ),
            },
        )

        self.assertEqual(resposta.status_code, 200)
        self.assertIn('8192 × 4096', str(resposta.context['form'].errors))
        self.assertFalse(self.usuario.perfil_membro.foto_perfil)

    def test_atividades_mostram_interacoes_recebidas(self):
        publicacao = Publicacao.objects.create(autor=self.usuario, conteudo='Minha publicação.')
        Curtida.objects.create(usuario=self.outro, publicacao=publicacao)
        Comentario.objects.create(
            autor=self.outro,
            publicacao=publicacao,
            conteudo='Comentário recebido.',
        )
        self.client.force_login(self.usuario)

        resposta = self.client.get(reverse('comunidade:atividades'))

        self.assertContains(resposta, 'curtiu sua publicação')
        self.assertContains(resposta, 'Comentário recebido.')

    def test_atividade_de_criador_exibe_os_dois_emblemas(self):
        PerfilMembro.objects.filter(usuario=self.usuario).update(
            is_criador=True,
            nome_publico='Outro nome',
        )
        publicacao = Publicacao.objects.create(
            autor=self.outro,
            conteudo='Publicação de membro.',
        )
        Comentario.objects.create(
            autor=self.usuario,
            publicacao=publicacao,
            conteudo='Comentário do criador.',
        )
        self.client.force_login(self.outro)

        resposta = self.client.get(reverse('comunidade:atividades'))

        self.assertContains(resposta, 'MattinMors')
        self.assertContains(resposta, 'Criador da obra')
        self.assertContains(resposta, 'Autor')

    def test_visitante_nao_acessa_atividades_e_pode_ver_perfil_publico(self):
        resposta_atividades = self.client.get(reverse('comunidade:atividades'))
        resposta_perfil = self.client.get(
            reverse('comunidade:perfil_publico', args=(self.usuario.username,)),
        )

        self.assertEqual(resposta_atividades.status_code, 302)
        self.assertIn(reverse('contas:login'), resposta_atividades['Location'])
        self.assertEqual(resposta_perfil.status_code, 200)
        self.assertContains(resposta_perfil, '@leitora-comunidade')

    def test_exclusoes_exigem_post_e_protecao_csrf(self):
        publicacao = Publicacao.objects.create(autor=self.usuario, conteudo='Minha publicação.')
        cliente = Client(enforce_csrf_checks=True)
        cliente.force_login(self.usuario)

        resposta = cliente.post(
            reverse('comunidade:excluir_publicacao', args=(publicacao.pk,)),
        )

        self.assertEqual(resposta.status_code, 403)
        self.assertTrue(Publicacao.objects.filter(pk=publicacao.pk).exists())

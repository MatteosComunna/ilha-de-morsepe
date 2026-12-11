from datetime import timedelta

from django.contrib import admin
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.db import IntegrityError, transaction
from django.test import Client
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from inicio.models import BlocoCapitulo, Capitulo

from .models import Favorito, HistoricoLeitura, PerfilMembro, ProgressoLeitura

User = get_user_model()


class AreaMembrosTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username='leitora',
            email='leitora@example.test',
            password='Sombra-Lunar-2026-Segura!',
        )

    def test_usuario_novo_recebe_perfil(self):
        self.assertTrue(PerfilMembro.objects.filter(usuario=self.user).exists())

    def test_cadastro_valida_dados_e_cria_usuario(self):
        response = self.client.post(reverse('contas:cadastro'), {
            'username': 'novo_leitor',
            'email': 'novo@example.test',
            'password1': 'Floresta-Noturna-2026-Segura!',
            'password2': 'Floresta-Noturna-2026-Segura!',
        })
        self.assertRedirects(response, reverse('contas:login'))
        novo_usuario = User.objects.get(username='novo_leitor')
        self.assertTrue(PerfilMembro.objects.filter(usuario=novo_usuario).exists())

    def test_cadastro_rejeita_email_duplicado_sem_diferenciar_caixa(self):
        response = self.client.post(reverse('contas:cadastro'), {
            'username': 'outra_conta',
            'email': 'LEITORA@example.test',
            'password1': 'Floresta-Noturna-2026-Segura!',
            'password2': 'Floresta-Noturna-2026-Segura!',
        })
        self.assertEqual(response.status_code, 200)
        self.assertFalse(User.objects.filter(username='outra_conta').exists())

    def test_login_e_logout_por_post(self):
        response = self.client.post(reverse('contas:login'), {
            'username': 'leitora',
            'password': 'Sombra-Lunar-2026-Segura!',
        })
        self.assertRedirects(response, reverse('contas:perfil'))
        self.assertEqual(self.client.get(reverse('contas:perfil')).status_code, 200)

        logout_response = self.client.post(reverse('contas:logout'))
        self.assertRedirects(logout_response, reverse('contas:login'))
        self.assertRedirects(
            self.client.get(reverse('contas:perfil')),
            f"{reverse('contas:login')}?next={reverse('contas:perfil')}",
        )

    def test_logout_nao_aceita_get(self):
        self.assertEqual(self.client.get(reverse('contas:logout')).status_code, 405)

    def test_perfil_exige_login(self):
        response = self.client.get(reverse('contas:perfil'))
        self.assertRedirects(
            response,
            f"{reverse('contas:login')}?next={reverse('contas:perfil')}",
        )

    def test_entrada_da_area_redireciona_conforme_autenticacao(self):
        url = reverse('contas:inicio')
        self.assertRedirects(self.client.get(url), reverse('contas:login'))
        self.client.force_login(self.user)
        self.assertRedirects(self.client.get(url), reverse('contas:perfil'))

    def test_edicao_do_perfil_afeta_apenas_o_usuario_autenticado(self):
        outro = User.objects.create_user(
            username='outro_leitor',
            email='outro@example.test',
            password='Sombra-Lunar-2026-Segura!',
        )
        self.client.force_login(self.user)
        response = self.client.post(reverse('contas:perfil'), {
            'nome_publico': 'Leitora da Ilha',
            'biografia': 'Acompanho os registros da ilha.',
            'usuario': outro.pk,
        })
        self.assertRedirects(response, reverse('contas:perfil'))
        self.user.refresh_from_db()
        outro.refresh_from_db()
        self.assertEqual(self.user.perfil_membro.nome_publico, 'Leitora da Ilha')
        self.assertEqual(outro.perfil_membro.nome_publico, '')

    def test_historico_e_progresso_do_perfil_sao_filtrados_por_usuario(self):
        outro = User.objects.create_user(
            username='outro_leitor',
            email='outro@example.test',
            password='Sombra-Lunar-2026-Segura!',
        )
        capitulo_a = Capitulo.objects.create(
            formato=Capitulo.Formato.LITERATURA,
            numero=90,
            titulo='Registro da leitora',
            publicado=True,
        )
        capitulo_b = Capitulo.objects.create(
            formato=Capitulo.Formato.LITERATURA,
            numero=91,
            titulo='Registro de outra pessoa',
            publicado=True,
        )
        HistoricoLeitura.objects.create(usuario=self.user, capitulo=capitulo_a)
        HistoricoLeitura.objects.create(usuario=outro, capitulo=capitulo_b)
        ProgressoLeitura.objects.create(
            usuario=self.user, capitulo=capitulo_a, ultima_posicao=3, percentual=25,
        )
        ProgressoLeitura.objects.create(
            usuario=outro, capitulo=capitulo_b, ultima_posicao=7, percentual=70,
        )

        self.client.force_login(self.user)
        response = self.client.get(reverse('contas:perfil'))
        self.assertContains(response, 'Registro da leitora')
        self.assertNotContains(response, 'Registro de outra pessoa')

    def test_perfil_mostra_apenas_os_cinco_historicos_mais_recentes(self):
        agora = timezone.now()
        capitulos = []
        for indice in range(7):
            capitulo = Capitulo.objects.create(
                formato=Capitulo.Formato.LITERATURA,
                numero=100 + indice,
                titulo=f'Capítulo histórico {indice + 1}',
                publicado=True,
            )
            registro = HistoricoLeitura.objects.create(
                usuario=self.user,
                capitulo=capitulo,
            )
            HistoricoLeitura.objects.filter(pk=registro.pk).update(
                consultado_em=agora - timedelta(minutes=indice),
            )
            capitulos.append(capitulo)

        outro = User.objects.create_user(
            username='outro_leitor',
            email='outro@example.test',
            password='Sombra-Lunar-2026-Segura!',
        )
        capitulo_de_outro = Capitulo.objects.create(
            formato=Capitulo.Formato.LITERATURA,
            numero=107,
            titulo='Histórico de outro membro',
            publicado=True,
        )
        HistoricoLeitura.objects.create(usuario=outro, capitulo=capitulo_de_outro)

        self.client.force_login(self.user)
        response = self.client.get(reverse('contas:perfil'))

        registros_exibidos = list(response.context['historico'])
        self.assertEqual(len(registros_exibidos), 5)
        self.assertEqual(
            [registro.capitulo_id for registro in registros_exibidos],
            [capitulo.pk for capitulo in capitulos[:5]],
        )
        self.assertEqual(HistoricoLeitura.objects.filter(usuario=self.user).count(), 7)
        self.assertNotContains(response, 'Histórico de outro membro')

    def test_perfil_e_registros_estao_no_admin(self):
        self.assertTrue(admin.site.is_registered(PerfilMembro))
        self.assertTrue(admin.site.is_registered(HistoricoLeitura))
        self.assertTrue(admin.site.is_registered(ProgressoLeitura))

    def test_membro_pode_favoritar_e_desfavoritar_capitulo(self):
        capitulo = Capitulo.objects.create(
            formato=Capitulo.Formato.LITERATURA,
            numero=108,
            titulo='Capítulo favorito',
            publicado=True,
        )
        self.client.force_login(self.user)
        url = reverse('contas:alternar_favorito', args=[capitulo.pk])

        adicionado = self.client.post(url)
        self.assertEqual(adicionado.status_code, 200)
        self.assertTrue(adicionado.json()['favoritado'])
        self.assertTrue(Favorito.objects.filter(usuario=self.user, capitulo=capitulo).exists())

        removido = self.client.post(url)
        self.assertEqual(removido.status_code, 200)
        self.assertFalse(removido.json()['favoritado'])
        self.assertFalse(Favorito.objects.filter(usuario=self.user, capitulo=capitulo).exists())

    def test_banco_impede_duplicar_favorito_do_mesmo_usuario_e_capitulo(self):
        capitulo = Capitulo.objects.create(
            formato=Capitulo.Formato.LITERATURA,
            numero=117,
            titulo='Capítulo sem duplicatas',
            publicado=True,
        )
        Favorito.objects.create(usuario=self.user, capitulo=capitulo)

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Favorito.objects.create(usuario=self.user, capitulo=capitulo)

    def test_alternar_favorito_exige_csrf(self):
        capitulo = Capitulo.objects.create(
            formato=Capitulo.Formato.LITERATURA,
            numero=118,
            titulo='Capítulo protegido por CSRF',
            publicado=True,
        )
        cliente = Client(enforce_csrf_checks=True)
        cliente.force_login(self.user)
        cliente.get(reverse('home'))
        url = reverse('contas:alternar_favorito', args=[capitulo.pk])

        rejeitado = cliente.post(url)
        self.assertEqual(rejeitado.status_code, 403)

        token = cliente.cookies['csrftoken'].value
        aceito = cliente.post(url, HTTP_X_CSRFTOKEN=token)
        self.assertEqual(aceito.status_code, 200)

    def test_visitante_nao_pode_salvar_favoritos(self):
        capitulo = Capitulo.objects.create(
            formato=Capitulo.Formato.LITERATURA,
            numero=109,
            titulo='Capítulo para visitante',
            publicado=True,
        )

        response = self.client.post(
            reverse('contas:alternar_favorito', args=[capitulo.pk]),
        )

        self.assertRedirects(
            response,
            f"{reverse('contas:login')}?next={reverse('contas:alternar_favorito', args=[capitulo.pk])}",
        )
        self.assertFalse(Favorito.objects.filter(capitulo=capitulo).exists())

    def test_favoritos_sao_isolados_por_membro_e_exibidos_do_mais_recente(self):
        capitulos = []
        for indice in range(3):
            capitulo = Capitulo.objects.create(
                formato=Capitulo.Formato.LITERATURA,
                numero=110 + indice,
                titulo=f'Favorito {indice + 1}',
                publicado=True,
            )
            favorito = Favorito.objects.create(usuario=self.user, capitulo=capitulo)
            Favorito.objects.filter(pk=favorito.pk).update(
                criado_em=timezone.now() - timedelta(minutes=indice),
            )
            capitulos.append(capitulo)

        outro = User.objects.create_user(
            username='outro_leitor',
            email='outro@example.test',
            password='Sombra-Lunar-2026-Segura!',
        )
        capitulo_de_outro = Capitulo.objects.create(
            formato=Capitulo.Formato.LITERATURA,
            numero=113,
            titulo='Favorito privado de outra conta',
            publicado=True,
        )
        Favorito.objects.create(usuario=outro, capitulo=capitulo_de_outro)

        self.client.force_login(self.user)
        response = self.client.get(reverse('contas:perfil'))

        exibidos = list(response.context['favoritos'])
        self.assertEqual([item.capitulo_id for item in exibidos], [item.pk for item in capitulos])
        self.assertNotContains(response, 'Favorito privado de outra conta')

    def test_remover_favorito_no_perfil_afeta_somente_o_dono(self):
        outro = User.objects.create_user(
            username='outro_leitor',
            email='outro@example.test',
            password='Sombra-Lunar-2026-Segura!',
        )
        capitulo = Capitulo.objects.create(
            formato=Capitulo.Formato.LITERATURA,
            numero=114,
            titulo='Favorito compartilhado entre contas',
            publicado=True,
        )
        Favorito.objects.create(usuario=self.user, capitulo=capitulo)
        Favorito.objects.create(usuario=outro, capitulo=capitulo)
        self.client.force_login(self.user)

        response = self.client.post(
            reverse('contas:remover_favorito', args=[capitulo.pk]),
        )

        self.assertRedirects(response, reverse('contas:perfil'))
        self.assertFalse(Favorito.objects.filter(usuario=self.user, capitulo=capitulo).exists())
        self.assertTrue(Favorito.objects.filter(usuario=outro, capitulo=capitulo).exists())

    def test_home_serializa_o_estado_individual_do_favorito(self):
        capitulo = Capitulo.objects.create(
            formato=Capitulo.Formato.LITERATURA,
            numero=115,
            titulo='Capítulo marcado',
            publicado=True,
        )
        Favorito.objects.create(usuario=self.user, capitulo=capitulo)
        self.client.force_login(self.user)

        response = self.client.get(reverse('home'))

        dados_capitulo = next(
            item for item in response.context['capitulos_json']
            if item['id'] == capitulo.pk
        )
        self.assertTrue(dados_capitulo['favoritado'])

    def test_capitulo_restrito_nao_pode_ser_favoritado_sem_permissao(self):
        capitulo = Capitulo.objects.create(
            formato=Capitulo.Formato.LITERATURA,
            numero=116,
            titulo='Capítulo restrito',
            publicado=True,
            nivel_acesso=Capitulo.NivelAcesso.RESTRITO,
        )
        self.client.force_login(self.user)

        response = self.client.post(
            reverse('contas:alternar_favorito', args=[capitulo.pk]),
        )

        self.assertEqual(response.status_code, 403)
        self.assertFalse(Favorito.objects.filter(usuario=self.user, capitulo=capitulo).exists())

    def criar_capitulo_com_blocos(self, **kwargs):
        dados = {
            'formato': Capitulo.Formato.LITERATURA,
            'numero': 92,
            'titulo': 'Leitura de teste',
            'publicado': True,
        }
        dados.update(kwargs)
        capitulo = Capitulo.objects.create(**dados)
        blocos = [
            BlocoCapitulo.objects.create(capitulo=capitulo, ordem=1, texto='Primeiro bloco.'),
            BlocoCapitulo.objects.create(capitulo=capitulo, ordem=2, texto='Segundo bloco.'),
        ]
        return capitulo, blocos

    def test_abertura_autenticada_registra_historico_e_retorna_progresso_salvo(self):
        capitulo, _ = self.criar_capitulo_com_blocos()
        self.client.force_login(self.user)

        response = self.client.post(reverse('contas:iniciar_leitura', args=[capitulo.pk]))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['progresso_salvo'], False)
        self.assertTrue(HistoricoLeitura.objects.filter(usuario=self.user, capitulo=capitulo).exists())

    def test_salvamento_calcula_percentual_no_servidor_e_atualiza_historico(self):
        capitulo, blocos = self.criar_capitulo_com_blocos()
        self.client.force_login(self.user)
        url = reverse('contas:iniciar_leitura', args=[capitulo.pk])
        self.client.post(url)

        response = self.client.post(
            reverse('contas:salvar_progresso', args=[capitulo.pk]),
            {'posicao': str(blocos[0].pk), 'percentual': '100'},
        )

        self.assertEqual(response.status_code, 200)
        progresso = ProgressoLeitura.objects.get(usuario=self.user, capitulo=capitulo)
        self.assertEqual(float(progresso.percentual), 50)
        self.assertEqual(progresso.ultima_posicao, blocos[0].pk)
        self.assertEqual(
            HistoricoLeitura.objects.get(usuario=self.user, capitulo=capitulo).posicao_final,
            blocos[0].pk,
        )

    def test_ultimo_bloco_so_conclui_com_confirmacao_do_marcador_final(self):
        capitulo, blocos = self.criar_capitulo_com_blocos(numero=96)
        self.client.force_login(self.user)
        url = reverse('contas:salvar_progresso', args=[capitulo.pk])

        resposta_intermediaria = self.client.post(url, {'posicao': str(blocos[-1].pk)})
        progresso = ProgressoLeitura.objects.get(usuario=self.user, capitulo=capitulo)
        self.assertEqual(resposta_intermediaria.status_code, 200)
        self.assertEqual(float(progresso.percentual), 99)
        self.assertFalse(progresso.concluido)

        resposta_conclusao = self.client.post(url, {
            'posicao': str(blocos[-1].pk),
            'concluido': '1',
        })
        progresso.refresh_from_db()
        self.assertEqual(resposta_conclusao.status_code, 200)
        self.assertEqual(float(progresso.percentual), 100)
        self.assertTrue(progresso.concluido)

    def test_capitulo_sem_blocos_pode_ser_concluido_no_marcador(self):
        capitulo = Capitulo.objects.create(
            formato=Capitulo.Formato.LITERATURA,
            numero=97,
            titulo='Capítulo sem blocos',
            publicado=True,
            resumo='Resumo mostrado pelo leitor.',
        )
        self.client.force_login(self.user)

        response = self.client.post(
            reverse('contas:salvar_progresso', args=[capitulo.pk]),
            {'posicao': '0', 'concluido': '1'},
        )

        progresso = ProgressoLeitura.objects.get(usuario=self.user, capitulo=capitulo)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(float(progresso.percentual), 100)
        self.assertTrue(progresso.concluido)

    def test_visitante_nao_registra_historico_nem_progresso(self):
        capitulo, _ = self.criar_capitulo_com_blocos()

        self.client.post(reverse('contas:iniciar_leitura', args=[capitulo.pk]))
        self.client.post(reverse('contas:salvar_progresso', args=[capitulo.pk]), {'posicao': '1'})

        self.assertFalse(HistoricoLeitura.objects.filter(capitulo=capitulo).exists())
        self.assertFalse(ProgressoLeitura.objects.filter(capitulo=capitulo).exists())

    def test_home_exibe_leitor_e_disponibiliza_cookie_csrf(self):
        self.criar_capitulo_com_blocos()

        response = self.client.get(reverse('home'))

        self.assertEqual(response.status_code, 200)
        self.assertIn('csrftoken', response.cookies)
        self.assertContains(response, 'leitor-retomar')

    def test_posicao_de_outro_capitulo_e_rejeitada(self):
        capitulo_a, _ = self.criar_capitulo_com_blocos(numero=93)
        capitulo_b, blocos_b = self.criar_capitulo_com_blocos(numero=94)
        self.client.force_login(self.user)

        response = self.client.post(
            reverse('contas:salvar_progresso', args=[capitulo_a.pk]),
            {'posicao': str(blocos_b[0].pk)},
        )

        self.assertEqual(response.status_code, 400)
        self.assertFalse(ProgressoLeitura.objects.filter(usuario=self.user, capitulo=capitulo_a).exists())

    def test_capitulo_restrito_exige_permissao_no_servidor(self):
        capitulo, _ = self.criar_capitulo_com_blocos(
            nivel_acesso=Capitulo.NivelAcesso.RESTRITO,
        )
        self.client.force_login(self.user)

        resposta_bloqueada = self.client.post(
            reverse('contas:iniciar_leitura', args=[capitulo.pk]),
        )
        self.assertEqual(resposta_bloqueada.status_code, 403)
        self.assertFalse(HistoricoLeitura.objects.filter(usuario=self.user, capitulo=capitulo).exists())

        assinantes, _ = Group.objects.get_or_create(name='assinantes')
        self.user.groups.add(assinantes)
        resposta_permitida = self.client.post(
            reverse('contas:iniciar_leitura', args=[capitulo.pk]),
        )
        self.assertEqual(resposta_permitida.status_code, 200)

    def test_capitulo_temporariamente_retido_bloqueia_endpoints_de_membros(self):
        capitulo = Capitulo.objects.filter(
            formato=Capitulo.Formato.LITERATURA,
            numero=8,
        ).first()
        if capitulo is None:
            capitulo = Capitulo.objects.create(
                formato=Capitulo.Formato.LITERATURA,
                numero=8,
                titulo='Capítulo temporariamente retido',
                publicado=True,
            )
        capitulo.publicado = True
        capitulo.save(update_fields=('publicado',))
        self.client.force_login(self.user)

        for nome_rota in ('iniciar_leitura', 'salvar_progresso', 'alternar_favorito'):
            response = self.client.post(
                reverse(f'contas:{nome_rota}', args=[capitulo.pk]),
                {'posicao': '0'},
            )
            self.assertEqual(response.status_code, 403)

        self.assertFalse(HistoricoLeitura.objects.filter(capitulo=capitulo).exists())
        self.assertFalse(ProgressoLeitura.objects.filter(capitulo=capitulo).exists())
        self.assertFalse(Favorito.objects.filter(capitulo=capitulo).exists())

    def test_requisicoes_de_progresso_exigem_csrf(self):
        capitulo, _ = self.criar_capitulo_com_blocos()
        cliente = Client(enforce_csrf_checks=True)
        cliente.force_login(self.user)

        response = cliente.post(
            reverse('contas:iniciar_leitura', args=[capitulo.pk]),
        )

        self.assertEqual(response.status_code, 403)
        self.assertFalse(HistoricoLeitura.objects.filter(usuario=self.user, capitulo=capitulo).exists())

    def test_perfil_exibe_percentual_e_link_de_retomada(self):
        capitulo, bloco = self.criar_capitulo_com_blocos(numero=95)
        ProgressoLeitura.objects.create(
            usuario=self.user,
            capitulo=capitulo,
            ultima_posicao=bloco[0].pk,
            percentual=50,
        )
        HistoricoLeitura.objects.create(usuario=self.user, capitulo=capitulo)
        self.client.force_login(self.user)

        response = self.client.get(reverse('contas:perfil'))

        self.assertContains(response, '50%')
        self.assertContains(response, f'/?capitulo={capitulo.pk}')

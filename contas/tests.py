from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from decimal import Decimal
from threading import Barrier
from unittest.mock import patch
from uuid import uuid4

from django.contrib import admin
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.exceptions import ValidationError
from django.db import IntegrityError, close_old_connections, transaction
from django.test import Client
from django.test import TestCase
from django.test import RequestFactory
from django.test import TransactionTestCase, skipUnlessDBFeature
from django.urls import reverse
from django.utils import timezone

from inicio.models import BlocoCapitulo, Capitulo

from .models import (
    Contribuicao,
    Favorito,
    HistoricoLeitura,
    PerfilMembro,
    PeriodoBeneficio,
    ProgressoLeitura,
)
from .services import (
    conceder_periodo_beneficio,
    confirmar_contribuicao_e_conceder_beneficio,
)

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

    def test_perfil_exibe_distintivo_com_periodo_vigente(self):
        agora = timezone.now()
        PeriodoBeneficio.objects.create(
            usuario=self.user,
            inicio_em=agora - timedelta(days=1),
            fim_em=agora + timedelta(days=1),
        )
        self.client.force_login(self.user)

        response = self.client.get(reverse('contas:perfil'))

        self.assertTrue(response.context['apoiador_ativo'])
        self.assertContains(response, 'distintivo-apoiador')
        self.assertContains(response, 'APOIADOR')

    def test_periodo_futuro_ou_expirado_nao_exibe_distintivo(self):
        agora = timezone.now()
        self.client.force_login(self.user)
        perfil_url = reverse('contas:perfil')

        PeriodoBeneficio.objects.create(
            usuario=self.user,
            inicio_em=agora + timedelta(days=1),
            fim_em=agora + timedelta(days=31),
        )
        resposta_futuro = self.client.get(perfil_url)
        self.assertFalse(resposta_futuro.context['apoiador_ativo'])
        self.assertNotContains(resposta_futuro, 'APOIADOR')

        PeriodoBeneficio.objects.filter(usuario=self.user).delete()
        PeriodoBeneficio.objects.create(
            usuario=self.user,
            inicio_em=agora - timedelta(days=31),
            fim_em=agora - timedelta(days=1),
        )
        resposta_expirado = self.client.get(perfil_url)
        self.assertFalse(resposta_expirado.context['apoiador_ativo'])
        self.assertNotContains(resposta_expirado, 'APOIADOR')

    def test_grupo_assinantes_ou_is_staff_nao_define_distintivo(self):
        grupo, _ = Group.objects.get_or_create(name='assinantes')
        self.user.groups.add(grupo)
        self.user.is_staff = True
        self.user.save(update_fields=('is_staff',))
        self.client.force_login(self.user)

        response = self.client.get(reverse('contas:perfil'))

        self.assertFalse(response.context['apoiador_ativo'])
        self.assertNotContains(response, 'APOIADOR')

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

    def test_acesso_restrito_por_estado_da_conta(self):
        capitulo, _ = self.criar_capitulo_com_blocos(
            numero=98,
            nivel_acesso=Capitulo.NivelAcesso.RESTRITO,
        )
        assinantes, _ = Group.objects.get_or_create(name='assinantes')

        apoiador_ativo = User.objects.create_user(username='apoiador-ativo')
        apoiador_ativo.groups.add(assinantes)

        apoiador_revogado = User.objects.create_user(username='apoiador-revogado')
        apoiador_revogado.groups.add(assinantes)
        apoiador_revogado.groups.remove(assinantes)

        administrador = User.objects.create_user(
            username='administrador-acesso',
            is_staff=True,
        )
        self.assertFalse(administrador.is_superuser)
        self.assertFalse(administrador.groups.filter(name='assinantes').exists())

        casos = (
            ('visitante', None, 302),
            ('membro gratuito', self.user, 403),
            ('apoiador ativo', apoiador_ativo, 200),
            ('acesso revogado', apoiador_revogado, 403),
            ('staff administrativo', administrador, 200),
        )
        url = reverse('contas:iniciar_leitura', args=[capitulo.pk])
        for papel, usuario, status_esperado in casos:
            with self.subTest(papel=papel):
                self.client.logout()
                if usuario is not None:
                    self.client.force_login(usuario)
                resposta = self.client.post(url)
                self.assertEqual(resposta.status_code, status_esperado)

    def test_revogar_acesso_nao_apaga_historico_progresso_ou_favorito(self):
        capitulo, blocos = self.criar_capitulo_com_blocos(
            numero=99,
            nivel_acesso=Capitulo.NivelAcesso.RESTRITO,
        )
        assinantes, _ = Group.objects.get_or_create(name='assinantes')
        self.user.groups.add(assinantes)
        self.client.force_login(self.user)

        resposta_abertura = self.client.post(
            reverse('contas:iniciar_leitura', args=[capitulo.pk]),
        )
        resposta_progresso = self.client.post(
            reverse('contas:salvar_progresso', args=[capitulo.pk]),
            {'posicao': str(blocos[0].pk)},
        )
        resposta_favorito = self.client.post(
            reverse('contas:alternar_favorito', args=[capitulo.pk]),
        )
        self.assertEqual(resposta_abertura.status_code, 200)
        self.assertEqual(resposta_progresso.status_code, 200)
        self.assertEqual(resposta_favorito.status_code, 200)

        historico = HistoricoLeitura.objects.get(
            usuario=self.user,
            capitulo=capitulo,
        )
        progresso = ProgressoLeitura.objects.get(
            usuario=self.user,
            capitulo=capitulo,
        )
        favorito = Favorito.objects.get(usuario=self.user, capitulo=capitulo)

        self.user.groups.remove(assinantes)
        urls = (
            reverse('contas:iniciar_leitura', args=[capitulo.pk]),
            reverse('contas:salvar_progresso', args=[capitulo.pk]),
            reverse('contas:alternar_favorito', args=[capitulo.pk]),
        )
        for url in urls:
            with self.subTest(url=url):
                self.assertEqual(
                    self.client.post(url, {'posicao': str(blocos[0].pk)}).status_code,
                    403,
                )

        resposta_perfil = self.client.get(reverse('contas:perfil'))
        self.assertEqual(resposta_perfil.status_code, 200)
        self.assertEqual(
            [registro.pk for registro in resposta_perfil.context['historico']],
            [historico.pk],
        )
        self.assertEqual(
            [registro.pk for registro in resposta_perfil.context['progressos']],
            [progresso.pk],
        )
        self.assertEqual(
            [registro.pk for registro in resposta_perfil.context['favoritos']],
            [favorito.pk],
        )
        self.assertFalse(resposta_perfil.context['favoritos'][0].pode_abrir)

    def test_capitulo_oito_volta_a_estar_disponivel_nos_endpoints_de_membros(self):
        capitulo = Capitulo.objects.filter(
            formato=Capitulo.Formato.LITERATURA,
            numero=8,
        ).first()
        if capitulo is None:
            capitulo = Capitulo.objects.create(
                formato=Capitulo.Formato.LITERATURA,
                numero=8,
                titulo='Capítulo oito disponível',
                publicado=True,
            )
        capitulo.publicado = True
        capitulo.save(update_fields=('publicado',))
        self.client.force_login(self.user)

        primeiro_bloco = capitulo.blocos.order_by('ordem', 'pk').first()
        posicao = str(primeiro_bloco.pk) if primeiro_bloco else '0'
        for nome_rota in ('iniciar_leitura', 'salvar_progresso', 'alternar_favorito'):
            response = self.client.post(
                reverse(f'contas:{nome_rota}', args=[capitulo.pk]),
                {'posicao': posicao},
            )
            self.assertEqual(response.status_code, 200)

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


class PeriodoBeneficioTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='membro-periodo')

    def criar_periodo(self, inicio_em, fim_em):
        return PeriodoBeneficio.objects.create(
            usuario=self.user,
            inicio_em=inicio_em,
            fim_em=fim_em,
        )

    def test_periodo_ativo_inclui_inicio_e_exclui_fim(self):
        agora = timezone.now()
        periodo = self.criar_periodo(
            inicio_em=agora,
            fim_em=agora + timedelta(days=30),
        )

        self.assertTrue(timezone.is_aware(periodo.inicio_em))
        self.assertTrue(timezone.is_aware(periodo.fim_em))
        self.assertTrue(timezone.is_aware(periodo.criado_em))
        self.assertTrue(periodo.esta_ativo(agora))
        self.assertTrue(periodo.esta_ativo(periodo.inicio_em))
        self.assertFalse(periodo.esta_ativo(periodo.fim_em))
        self.assertTrue(
            PeriodoBeneficio.objects.ativos_em(agora)
            .filter(pk=periodo.pk)
            .exists()
        )

    def test_verificacao_usa_o_horario_atual_por_padrao(self):
        agora = timezone.now()
        periodo = self.criar_periodo(
            inicio_em=agora - timedelta(days=1),
            fim_em=agora + timedelta(days=1),
        )

        self.assertTrue(periodo.esta_ativo())
        self.assertTrue(
            PeriodoBeneficio.objects.ativos_em()
            .filter(pk=periodo.pk)
            .exists()
        )

    def test_periodo_expirado_nao_concede_beneficio(self):
        agora = timezone.now()
        periodo = self.criar_periodo(
            inicio_em=agora - timedelta(days=31),
            fim_em=agora - timedelta(seconds=1),
        )

        self.assertFalse(periodo.esta_ativo(agora))
        self.assertFalse(
            PeriodoBeneficio.objects.ativos_em(agora)
            .filter(usuario=self.user)
            .exists()
        )

    def test_periodo_futuro_so_fica_ativo_a_partir_do_inicio(self):
        agora = timezone.now()
        inicio_futuro = agora + timedelta(days=1)
        periodo = self.criar_periodo(
            inicio_em=inicio_futuro,
            fim_em=inicio_futuro + timedelta(days=30),
        )

        self.assertFalse(periodo.esta_ativo(agora))
        self.assertTrue(periodo.esta_ativo(inicio_futuro))
        self.assertFalse(
            PeriodoBeneficio.objects.ativos_em(agora)
            .filter(usuario=self.user)
            .exists()
        )
        self.assertTrue(
            PeriodoBeneficio.objects.ativos_em(inicio_futuro)
            .filter(pk=periodo.pk)
            .exists()
        )

    def test_novo_periodo_preserva_periodos_anteriores(self):
        agora = timezone.now()
        periodo_anterior = self.criar_periodo(
            inicio_em=agora - timedelta(days=60),
            fim_em=agora - timedelta(days=30),
        )
        periodo_novo = self.criar_periodo(
            inicio_em=agora,
            fim_em=agora + timedelta(days=30),
        )

        self.assertEqual(self.user.periodos_beneficio.count(), 2)
        self.assertNotEqual(periodo_anterior.pk, periodo_novo.pk)
        self.assertTrue(
            PeriodoBeneficio.objects.filter(
                pk=periodo_anterior.pk,
                inicio_em=agora - timedelta(days=60),
                fim_em=agora - timedelta(days=30),
            ).exists()
        )
        self.assertTrue(periodo_novo.esta_ativo(agora))

    def test_periodo_rejeita_termino_igual_ou_anterior_ao_inicio(self):
        agora = timezone.now()
        periodo = PeriodoBeneficio(
            usuario=self.user,
            inicio_em=agora,
            fim_em=agora,
        )

        with self.assertRaises(ValidationError):
            periodo.full_clean()

    def test_periodo_rejeita_sobreposicao_e_aceita_contiguidade(self):
        agora = timezone.now()
        periodo = self.criar_periodo(
            inicio_em=agora,
            fim_em=agora + timedelta(days=30),
        )
        sobreposto = PeriodoBeneficio(
            usuario=self.user,
            inicio_em=agora + timedelta(days=10),
            fim_em=agora + timedelta(days=40),
        )
        contiguo = PeriodoBeneficio(
            usuario=self.user,
            inicio_em=periodo.fim_em,
            fim_em=periodo.fim_em + timedelta(days=30),
        )

        with self.assertRaises(ValidationError):
            sobreposto.full_clean()
        contiguo.full_clean()

    def test_instantes_sem_fuso_sao_rejeitados(self):
        agora = timezone.now()
        periodo = self.criar_periodo(
            inicio_em=agora,
            fim_em=agora + timedelta(days=30),
        )

        with self.assertRaises(ValueError):
            periodo.esta_ativo(timezone.make_naive(agora))
        with self.assertRaises(ValueError):
            PeriodoBeneficio.objects.ativos_em(timezone.make_naive(agora))

    def test_periodo_registrado_no_admin_nao_concede_acesso_admin_a_apoiadores(self):
        grupo, _ = Group.objects.get_or_create(name='assinantes')
        self.user.groups.add(grupo)
        request = RequestFactory().get('/admin/')
        request.user = self.user
        admin_model = admin.site._registry[PeriodoBeneficio]

        self.assertTrue(admin.site.is_registered(PeriodoBeneficio))
        self.assertFalse(admin.site.has_permission(request))
        self.assertFalse(admin_model.has_view_permission(request))
        self.assertFalse(admin_model.has_add_permission(request))
        self.assertFalse(admin_model.has_change_permission(request))
        self.assertFalse(admin_model.has_delete_permission(request))


class ConcessaoBeneficioTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='apoiador-servico')

    def conceder_em(self, chave, instante):
        with patch('contas.services.timezone.now', return_value=instante):
            return conceder_periodo_beneficio(self.user, chave)

    def test_primeiro_apoio_comeca_agora_e_concede_trinta_dias(self):
        agora = timezone.now()
        chave = uuid4()

        periodo = self.conceder_em(chave, agora)

        self.assertEqual(periodo.inicio_em, agora)
        self.assertEqual(periodo.fim_em, agora + timedelta(days=30))
        self.assertEqual(periodo.chave_idempotencia, chave)

    def test_renovacao_antecipada_comeca_no_fim_do_periodo_ativo(self):
        agora = timezone.now()
        periodo_atual = self.conceder_em(uuid4(), agora)
        renovado_em = agora + timedelta(days=12)

        renovacao = self.conceder_em(uuid4(), renovado_em)

        self.assertEqual(renovacao.inicio_em, periodo_atual.fim_em)
        self.assertEqual(
            renovacao.fim_em,
            periodo_atual.fim_em + timedelta(days=30),
        )
        self.assertEqual(self.user.periodos_beneficio.count(), 2)

    def test_renovacao_apos_expiracao_comeca_no_momento_da_concessao(self):
        agora = timezone.now()
        periodo_anterior = self.conceder_em(uuid4(), agora)
        concedido_em = periodo_anterior.fim_em + timedelta(days=4)

        renovacao = self.conceder_em(uuid4(), concedido_em)

        self.assertEqual(renovacao.inicio_em, concedido_em)
        self.assertEqual(
            renovacao.fim_em,
            concedido_em + timedelta(days=30),
        )

    def test_multiplas_renovacoes_futuras_sao_acrescentadas_em_sequencia(self):
        agora = timezone.now()
        periodos = [
            self.conceder_em(uuid4(), agora)
            for _ in range(3)
        ]

        self.assertEqual(self.user.periodos_beneficio.count(), 3)
        self.assertEqual(periodos[1].inicio_em, periodos[0].fim_em)
        self.assertEqual(periodos[2].inicio_em, periodos[1].fim_em)
        self.assertEqual(
            periodos[2].fim_em,
            agora + timedelta(days=90),
        )

    def test_repetir_a_mesma_chave_nao_concede_dias_duplicados(self):
        agora = timezone.now()
        chave = uuid4()
        primeiro = self.conceder_em(chave, agora)
        repeticao = self.conceder_em(chave, agora + timedelta(days=5))

        self.assertEqual(repeticao.pk, primeiro.pk)
        self.assertEqual(self.user.periodos_beneficio.count(), 1)

    def test_chave_de_idempotencia_nao_pode_ser_reutilizada_por_outro_usuario(self):
        chave = uuid4()
        self.conceder_em(chave, timezone.now())
        outro_usuario = User.objects.create_user(username='outro-apoiador-servico')

        with self.assertRaises(ValidationError):
            conceder_periodo_beneficio(outro_usuario, chave)

        self.assertEqual(self.user.periodos_beneficio.count(), 1)
        self.assertEqual(outro_usuario.periodos_beneficio.count(), 0)

    def test_chave_de_idempotencia_deve_ser_uuid(self):
        with self.assertRaises(ValidationError):
            conceder_periodo_beneficio(self.user, 'não-é-uuid')


@skipUnlessDBFeature('has_select_for_update')
class ConcessaoBeneficioConcorrenciaTests(TransactionTestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='apoiador-concorrente')

    def conceder_concorrente(self, barreira, chave, usuario_id):
        close_old_connections()
        try:
            usuario = User.objects.get(pk=usuario_id)
            barreira.wait(timeout=10)
            return conceder_periodo_beneficio(usuario, chave).pk
        finally:
            close_old_connections()

    def executar_concorrentes(self, chaves):
        barreira = Barrier(len(chaves))
        usuario_id = self.user.pk
        with ThreadPoolExecutor(max_workers=len(chaves)) as executor:
            futuros = [
                executor.submit(
                    self.conceder_concorrente,
                    barreira,
                    chave,
                    usuario_id,
                )
                for chave in chaves
            ]
            return [futuro.result(timeout=30) for futuro in futuros]

    def test_concessoes_concorrentes_preservam_dias_e_nao_sobrepoem_periodos(self):
        ids = self.executar_concorrentes((uuid4(), uuid4()))
        periodos = list(
            PeriodoBeneficio.objects.filter(usuario=self.user).order_by('inicio_em')
        )

        self.assertEqual(len(set(ids)), 2)
        self.assertEqual(len(periodos), 2)
        self.assertEqual(periodos[1].inicio_em, periodos[0].fim_em)

    def test_concessoes_concorrentes_com_mesma_chave_sao_idempotentes(self):
        chave = uuid4()

        ids = self.executar_concorrentes((chave, chave))

        self.assertEqual(ids[0], ids[1])
        self.assertEqual(PeriodoBeneficio.objects.filter(usuario=self.user).count(), 1)


class ContribuicaoTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='membro-contribuicao')

    def criar_contribuicao(self, **kwargs):
        dados = {
            'usuario': self.user,
            'valor': Decimal('10.00'),
        }
        dados.update(kwargs)
        return Contribuicao.objects.create(**dados)

    def test_cria_contribuicao_pendente_sem_conceder_beneficio(self):
        contribuicao = self.criar_contribuicao()

        self.assertEqual(contribuicao.status, Contribuicao.Status.PENDENTE)
        self.assertEqual(
            contribuicao.metodo_pagamento,
            Contribuicao.MetodoPagamento.PIX,
        )
        self.assertIsNone(contribuicao.confirmada_em)
        self.assertIsNone(contribuicao.periodo_beneficio)
        self.assertTrue(timezone.is_aware(contribuicao.criado_em))
        self.assertTrue(timezone.is_aware(contribuicao.atualizado_em))
        self.assertEqual(
            PeriodoBeneficio.objects.filter(usuario=self.user).count(),
            0,
        )

    def test_valor_deve_respeitar_o_minimo_de_dez_reais(self):
        for valor in (Decimal('0.00'), Decimal('-1.00'), Decimal('9.99')):
            with self.subTest(valor=valor):
                contribuicao = Contribuicao(
                    usuario=self.user,
                    valor=valor,
                )
                with self.assertRaises(ValidationError):
                    contribuicao.full_clean()

        contribuicao_valida = Contribuicao(
            usuario=self.user,
            valor=Decimal('10.00'),
        )
        contribuicao_valida.full_clean()

    def test_estados_permitidos_e_estado_invalido(self):
        for status in Contribuicao.Status.values:
            with self.subTest(status=status):
                contribuicao = Contribuicao(
                    usuario=self.user,
                    valor=Decimal('10.00'),
                    status=status,
                    confirmada_em=(
                        timezone.now()
                        if status == Contribuicao.Status.CONFIRMADA
                        else None
                    ),
                )
                contribuicao.full_clean()

        invalida = Contribuicao(
            usuario=self.user,
            valor=Decimal('10.00'),
            status='aguardando-pagamento',
        )
        with self.assertRaises(ValidationError):
            invalida.full_clean()

    def test_identificador_de_transacao_previne_duplicidade_no_banco(self):
        self.criar_contribuicao(identificador_transacao='pix-transacao-001')

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                self.criar_contribuicao(
                    identificador_transacao='pix-transacao-001',
                )

    def test_data_de_confirmacao_so_e_permitida_para_estado_confirmado(self):
        pendente_com_data = Contribuicao(
            usuario=self.user,
            valor=Decimal('10.00'),
            confirmada_em=timezone.now(),
        )
        confirmada_sem_data = Contribuicao(
            usuario=self.user,
            valor=Decimal('10.00'),
            status=Contribuicao.Status.CONFIRMADA,
        )
        confirmada_com_data = Contribuicao(
            usuario=self.user,
            valor=Decimal('10.00'),
            status=Contribuicao.Status.CONFIRMADA,
            confirmada_em=timezone.now(),
        )

        with self.assertRaises(ValidationError):
            pendente_com_data.full_clean()
        with self.assertRaises(ValidationError):
            confirmada_sem_data.full_clean()
        confirmada_com_data.full_clean()

    def test_relacao_com_periodo_e_opcional_e_deve_ser_do_mesmo_usuario(self):
        antiga = self.criar_contribuicao()
        agora = timezone.now()
        periodo = PeriodoBeneficio.objects.create(
            usuario=self.user,
            inicio_em=agora,
            fim_em=agora + timedelta(days=30),
        )
        vinculada = Contribuicao(
            usuario=self.user,
            valor=Decimal('10.00'),
            status=Contribuicao.Status.CONFIRMADA,
            confirmada_em=agora,
            periodo_beneficio=periodo,
        )

        vinculada.full_clean()
        vinculada.save()

        self.assertIsNone(antiga.periodo_beneficio)
        self.assertEqual(vinculada.periodo_beneficio, periodo)

        outro_usuario = User.objects.create_user(username='outro-membro-contribuicao')
        periodo_alheio = PeriodoBeneficio.objects.create(
            usuario=outro_usuario,
            inicio_em=agora,
            fim_em=agora + timedelta(days=30),
        )
        inconsistente = Contribuicao(
            usuario=self.user,
            valor=Decimal('10.00'),
            status=Contribuicao.Status.CONFIRMADA,
            confirmada_em=agora,
            periodo_beneficio=periodo_alheio,
        )
        with self.assertRaises(ValidationError):
            inconsistente.full_clean()

    def test_alterar_status_nao_cria_periodo_de_beneficio(self):
        contribuicao = self.criar_contribuicao()
        contribuicao.status = Contribuicao.Status.CONFIRMADA
        contribuicao.confirmada_em = timezone.now()
        contribuicao.save()

        self.assertEqual(PeriodoBeneficio.objects.filter(usuario=self.user).count(), 0)

    def test_admin_da_contribuicao_nao_permite_adicionar_alterar_ou_apagar(self):
        request = RequestFactory().get('/admin/')
        request.user = self.user
        admin_model = admin.site._registry[Contribuicao]

        self.assertTrue(admin.site.is_registered(Contribuicao))
        self.assertFalse(admin_model.has_add_permission(request))
        self.assertFalse(admin_model.has_change_permission(request))
        self.assertFalse(admin_model.has_delete_permission(request))


class ConfirmacaoContribuicaoTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='membro-confirmacao')

    def criar_contribuicao(self, **kwargs):
        dados = {
            'usuario': self.user,
            'valor': Decimal('10.00'),
        }
        dados.update(kwargs)
        return Contribuicao.objects.create(**dados)

    def test_confirma_pendente_concede_trinta_dias_e_vincula_periodo(self):
        contribuicao = self.criar_contribuicao()
        chave = uuid4()
        confirmada_em = timezone.now()

        with patch('contas.services.timezone.now', return_value=confirmada_em):
            resultado = confirmar_contribuicao_e_conceder_beneficio(
                contribuicao,
                chave,
            )

        resultado.refresh_from_db()
        periodo = resultado.periodo_beneficio
        self.assertEqual(resultado.status, Contribuicao.Status.CONFIRMADA)
        self.assertEqual(resultado.confirmada_em, confirmada_em)
        self.assertEqual(periodo.usuario, self.user)
        self.assertEqual(periodo.inicio_em, confirmada_em)
        self.assertEqual(periodo.fim_em, confirmada_em + timedelta(days=30))
        self.assertEqual(periodo.chave_idempotencia, chave)

    def test_reprocessamento_da_mesma_confirmacao_nao_duplica_periodo(self):
        contribuicao = self.criar_contribuicao()
        chave = uuid4()
        primeiro = confirmar_contribuicao_e_conceder_beneficio(
            contribuicao,
            chave,
        )
        periodo_id = primeiro.periodo_beneficio_id
        confirmada_em = primeiro.confirmada_em

        repeticao = confirmar_contribuicao_e_conceder_beneficio(
            contribuicao,
            chave,
        )

        self.assertEqual(repeticao.pk, primeiro.pk)
        self.assertEqual(repeticao.periodo_beneficio_id, periodo_id)
        self.assertEqual(repeticao.confirmada_em, confirmada_em)
        self.assertEqual(PeriodoBeneficio.objects.filter(usuario=self.user).count(), 1)

    def test_reprocessamento_com_outra_chave_e_rejeitado(self):
        contribuicao = self.criar_contribuicao()
        confirmar_contribuicao_e_conceder_beneficio(contribuicao, uuid4())

        with self.assertRaises(ValidationError):
            confirmar_contribuicao_e_conceder_beneficio(contribuicao, uuid4())

        self.assertEqual(PeriodoBeneficio.objects.filter(usuario=self.user).count(), 1)

    def test_estados_nao_pendentes_nao_recebem_beneficio(self):
        for status in (
            Contribuicao.Status.EXPIRADA,
            Contribuicao.Status.CANCELADA,
            Contribuicao.Status.REEMBOLSADA,
        ):
            with self.subTest(status=status):
                contribuicao = self.criar_contribuicao(status=status)
                with self.assertRaises(ValidationError):
                    confirmar_contribuicao_e_conceder_beneficio(
                        contribuicao,
                        uuid4(),
                    )
                contribuicao.refresh_from_db()
                self.assertEqual(contribuicao.status, status)
                self.assertIsNone(contribuicao.periodo_beneficio_id)

        confirmada_sem_periodo = self.criar_contribuicao(
            status=Contribuicao.Status.CONFIRMADA,
            confirmada_em=timezone.now(),
        )
        with self.assertRaises(ValidationError):
            confirmar_contribuicao_e_conceder_beneficio(
                confirmada_sem_periodo,
                uuid4(),
            )
        self.assertEqual(
            PeriodoBeneficio.objects.filter(usuario=self.user).count(),
            0,
        )

    def test_falha_na_concessao_reverte_a_confirmacao(self):
        contribuicao = self.criar_contribuicao()

        with patch(
            'contas.services.conceder_periodo_beneficio',
            side_effect=RuntimeError('falha simulada na concessão'),
        ):
            with self.assertRaises(RuntimeError):
                confirmar_contribuicao_e_conceder_beneficio(
                    contribuicao,
                    uuid4(),
                )

        contribuicao.refresh_from_db()
        self.assertEqual(contribuicao.status, Contribuicao.Status.PENDENTE)
        self.assertIsNone(contribuicao.confirmada_em)
        self.assertIsNone(contribuicao.periodo_beneficio_id)
        self.assertEqual(PeriodoBeneficio.objects.filter(usuario=self.user).count(), 0)

    def test_contribuicoes_distintas_respeitam_renovacao_antecipada(self):
        primeira = self.criar_contribuicao()
        segunda = self.criar_contribuicao()
        agora = timezone.now()

        with patch('contas.services.timezone.now', return_value=agora):
            primeira_confirmada = confirmar_contribuicao_e_conceder_beneficio(
                primeira,
                uuid4(),
            )
            segunda_confirmada = confirmar_contribuicao_e_conceder_beneficio(
                segunda,
                uuid4(),
            )

        self.assertEqual(
            segunda_confirmada.periodo_beneficio.inicio_em,
            primeira_confirmada.periodo_beneficio.fim_em,
        )
        self.assertEqual(self.user.periodos_beneficio.count(), 2)

    def test_alterar_status_sem_chamar_servico_nao_concede_beneficio(self):
        contribuicao = self.criar_contribuicao()
        contribuicao.status = Contribuicao.Status.CONFIRMADA
        contribuicao.confirmada_em = timezone.now()
        contribuicao.save()

        self.assertEqual(PeriodoBeneficio.objects.filter(usuario=self.user).count(), 0)


@skipUnlessDBFeature('has_select_for_update')
class ConfirmacaoContribuicaoConcorrenciaTests(TransactionTestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='membro-confirmacao-concorrente')
        self.contribuicoes = [
            Contribuicao.objects.create(
                usuario=self.user,
                valor=Decimal('10.00'),
            )
            for _ in range(2)
        ]

    def confirmar_concorrente(self, barreira, contribuicao_id):
        close_old_connections()
        try:
            contribuicao = Contribuicao.objects.get(pk=contribuicao_id)
            barreira.wait(timeout=10)
            resultado = confirmar_contribuicao_e_conceder_beneficio(
                contribuicao,
                uuid4(),
            )
            return resultado.periodo_beneficio_id
        finally:
            close_old_connections()

    def test_contribuicoes_simultaneas_do_mesmo_usuario_ficam_contiguas(self):
        barreira = Barrier(len(self.contribuicoes))
        with ThreadPoolExecutor(max_workers=len(self.contribuicoes)) as executor:
            futuros = [
                executor.submit(
                    self.confirmar_concorrente,
                    barreira,
                    contribuicao.pk,
                )
                for contribuicao in self.contribuicoes
            ]
            periodo_ids = [futuro.result(timeout=30) for futuro in futuros]

        periodos = list(
            PeriodoBeneficio.objects.filter(pk__in=periodo_ids).order_by('inicio_em')
        )
        self.assertEqual(len(periodos), 2)
        self.assertEqual(periodos[1].inicio_em, periodos[0].fim_em)

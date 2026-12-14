import json
from pathlib import Path

from django.contrib.auth.models import Group, User
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse

from .admin import ImagemGaleriaAdminForm
from .models import (
    AtributoEntidade,
    AtributoPersonagem,
    BlocoCapitulo,
    CategoriaGaleria,
    CategoriaUniverso,
    Capitulo,
    Documento,
    ImagemGaleria,
    RegistroUniverso,
)


class HomeCachePolicyTests(TestCase):
    def test_home_personalizada_nao_pode_ser_armazenada_em_cache_compartilhado(self):
        response = self.client.get(reverse('home'))

        self.assertIn('private', response['Cache-Control'].lower())
        self.assertIn('no-store', response['Cache-Control'].lower())
        self.assertIn('cookie', response['Vary'].lower())


class ArquivosTests(TestCase):
    def criar_documento(self, **kwargs):
        dados = {
            'slug': 'arquivo-de-teste',
            'categoria': Documento.Categoria.RELATORIOS,
            'tipo': 'Relatório',
            'titulo': 'Documento de teste',
            'identificacao': 'REG-001',
            'classificacao': Documento.Classificacao.PUBLICA,
            'publicado': True,
        }
        dados.update(kwargs)
        return Documento.objects.create(**dados)

    def test_home_agrupa_documentos_publicados_por_categoria_e_preserva_restricao(self):
        relatorio = self.criar_documento(
            slug='relatorio-publico',
            titulo='Relatório publicado',
        )
        documento = self.criar_documento(
            slug='documento-restrito',
            categoria=Documento.Categoria.DOCUMENTOS,
            titulo='Documento restrito publicado',
            nivel_acesso=Documento.NivelAcesso.RESTRITO,
            classificacao=Documento.Classificacao.RESTRITA,
            descricao_leitura='Resumo público de leitura.',
            descricao_assinantes='Detalhes exclusivos para assinantes.',
        )
        nao_publicado = self.criar_documento(
            slug='registro-nao-publicado',
            categoria=Documento.Categoria.REGISTROS,
            titulo='Registro ainda não publicado',
            publicado=False,
        )

        response = self.client.get('/')

        self.assertEqual(response.status_code, 200)
        grupos = {
            categoria['slug']: categoria['documentos']
            for categoria in response.context['documentos_categorias']
        }
        self.assertIn(relatorio.pk, [item.pk for item in grupos['relatorios']])
        self.assertNotIn(documento.pk, [item.pk for item in grupos['documentos']])
        todos_publicados = [
            item.pk
            for grupo in grupos.values()
            for item in grupo
        ]
        self.assertNotIn(nao_publicado.pk, todos_publicados)
        self.assertContains(response, 'data-categoria="todos"')
        self.assertContains(response, 'Relatório publicado')
        self.assertNotContains(response, 'Documento restrito publicado')
        self.assertNotContains(response, 'Registro ainda não publicado')

        self.assertNotIn(
            documento.pk,
            [item['id'] for item in response.context['documentos_json']],
        )


class FixturePublicoTests(TestCase):
    def test_fixture_publico_nao_contem_registros_restritos_e_preserva_oito_capitulos(self):
        caminho_fixture = Path(__file__).resolve().parent / 'fixtures' / 'site_content.json'
        registros = json.loads(caminho_fixture.read_text(encoding='utf-8'))

        capitulos = [item for item in registros if item['model'] == 'inicio.capitulo']
        self.assertEqual(len(capitulos), 8)
        for item in registros:
            campos = item['fields']
            self.assertNotEqual(campos.get('nivel_acesso'), 'restrito')
            self.assertNotEqual(campos.get('classificacao'), 'restrita')
            self.assertEqual(campos.get('descricao_assinantes', ''), '')


class CapituloRetidoDaPublicacaoTests(TestCase):
    def test_capitulo_oito_volta_a_aparecer_na_publicacao(self):
        capitulo = Capitulo.objects.filter(
            formato=Capitulo.Formato.LITERATURA,
            numero=8,
            publicado=True,
        ).first()
        if capitulo is None:
            capitulo = Capitulo.objects.create(
                formato=Capitulo.Formato.LITERATURA,
                numero=8,
                titulo='Capítulo temporariamente retido',
                publicado=True,
            )

        response = self.client.get('/')

        self.assertEqual(response.status_code, 200)
        self.assertIn(
            capitulo.pk,
            [item['id'] for item in response.context['capitulos_json']],
        )
        self.assertContains(response, capitulo.titulo)

    def test_capitulo_nove_restrito_aparece_com_selo_sem_entregar_blocos(self):
        capitulo = Capitulo.objects.create(
            formato=Capitulo.Formato.LITERATURA,
            numero=9,
            titulo='Capítulo nove exclusivo',
            resumo='Resumo público do capítulo nove.',
            publicado=True,
            nivel_acesso=Capitulo.NivelAcesso.RESTRITO,
            ordem=9,
        )
        texto_privado = 'Texto privado que não pode aparecer na resposta inicial.'
        BlocoCapitulo.objects.create(
            capitulo=capitulo,
            ordem=1,
            tipo=BlocoCapitulo.Tipo.PARAGRAFO,
            texto=texto_privado,
        )

        response = self.client.get('/')
        dados = next(
            item for item in response.context['capitulos_json']
            if item['id'] == capitulo.pk
        )

        self.assertTrue(dados['restrito'])
        self.assertEqual(dados['blocos'], [])
        self.assertContains(response, 'CONTEÚDO EXCLUSIVO PARA ASSINANTES')
        self.assertNotContains(response, texto_privado)

        administrador = User.objects.create_user(
            username='administrador-capitulo-nove',
            is_staff=True,
        )
        self.client.force_login(administrador)
        resposta_administrador = self.client.get('/')
        dados_administrador = next(
            item for item in resposta_administrador.context['capitulos_json']
            if item['id'] == capitulo.pk
        )
        self.assertEqual(dados_administrador['blocos'], [])
        self.assertNotContains(resposta_administrador, texto_privado)


class ImagensGaleriaPersistentesTests(TestCase):
    def setUp(self):
        self.categoria = CategoriaGaleria.objects.create(
            slug='testes-persistencia',
            titulo='Testes',
            mensagem_vazia_titulo='Sem imagens',
            mensagem_vazia='Nenhuma imagem.',
        )

    def criar_imagem(self, **kwargs):
        imagem = ImagemGaleria.objects.create(
            categoria=self.categoria,
            texto_alternativo='Imagem de teste',
            identificacao='IMG-TESTE',
            titulo='Imagem de teste',
            publicado=True,
            **kwargs,
        )
        imagem.imagem.save(
            'imagem-teste.jpg',
            SimpleUploadedFile('imagem-teste.jpg', b'conteudo-imagem-teste'),
            save=True,
        )
        self.addCleanup(imagem.imagem.delete, save=False)
        return imagem

    def test_imagem_publicada_e_entregue_pela_rota_do_site(self):
        imagem = self.criar_imagem()

        pagina = self.client.get('/')
        resposta_imagem = self.client.get(reverse('imagem_galeria', args=[imagem.pk]))
        resposta_arquivo_privado = self.client.get(imagem.imagem.url)

        self.assertEqual(pagina.status_code, 200)
        self.assertEqual(resposta_imagem.status_code, 200)
        self.assertEqual(resposta_arquivo_privado.status_code, 404)
        resposta_imagem.close()
        dados_galeria = str(pagina.context['galeria_json'])
        self.assertIn(reverse('imagem_galeria', args=[imagem.pk]), dados_galeria)

        staff = User.objects.create_user(username='staff-imagem-publica', is_staff=True)
        self.client.force_login(staff)
        resposta_staff = self.client.get(imagem.imagem.url)
        self.assertEqual(resposta_staff.status_code, 200)
        resposta_staff.close()

    def test_imagem_estatica_publica_preserva_url_publica(self):
        imagem = ImagemGaleria.objects.create(
            categoria=self.categoria,
            texto_alternativo='Imagem pública',
            identificacao='IMG-ESTATICA-PUBLICA',
            titulo='Imagem estática pública',
            imagem_estatica='inicio/galeria/imagem-publica.jpg',
            publicado=True,
        )

        resposta = self.client.get(reverse('home'))
        categoria = next(
            item for item in resposta.context['galeria_json']
            if item['slug'] == self.categoria.slug
        )

        self.assertEqual(
            categoria['imagens'][0]['url'],
            '/static/inicio/galeria/imagem-publica.jpg',
        )
        self.assertEqual(categoria['imagens'][0]['titulo'], imagem.titulo)

    def test_imagem_estatica_restrita_nao_e_emitida_na_home(self):
        imagem = ImagemGaleria.objects.create(
            categoria=self.categoria,
            texto_alternativo='Imagem restrita',
            identificacao='IMG-ESTATICA-RESTRITA',
            titulo='Imagem estática restrita',
            nivel_acesso=ImagemGaleria.NivelAcesso.RESTRITO,
            imagem_estatica='inicio/galeria/imagem-restrita.jpg',
            publicado=True,
        )
        membro = User.objects.create_user(username='membro-imagem-estatica')
        grupo, _ = Group.objects.get_or_create(name='assinantes')
        membro.groups.add(grupo)
        self.client.force_login(membro)

        resposta = self.client.get(reverse('home'))
        categoria = next(
            item for item in resposta.context['galeria_json']
            if item['slug'] == self.categoria.slug
        )

        self.assertEqual(categoria['imagens'], [])
        self.assertNotIn(imagem.imagem_estatica, str(resposta.context['galeria_json']))

    def test_admin_rejeita_imagem_estatica_restrita_e_aceita_publica(self):
        dados = {
            'categoria': str(self.categoria.pk),
            'imagem': '',
            'imagem_estatica': 'inicio/galeria/imagem.jpg',
            'texto_alternativo': 'Imagem de teste',
            'identificacao': 'IMG-ADMIN',
            'titulo': 'Imagem de teste',
            'descricao': '',
            'nivel_acesso': ImagemGaleria.NivelAcesso.RESTRITO,
            'publicado': 'on',
            'ordem': '0',
        }

        form_restrita = ImagemGaleriaAdminForm(data=dados)
        self.assertFalse(form_restrita.is_valid())
        self.assertIn('imagem_estatica', form_restrita.errors)

        dados['nivel_acesso'] = ImagemGaleria.NivelAcesso.DISPONIVEL
        form_publica = ImagemGaleriaAdminForm(data=dados)
        self.assertTrue(form_publica.is_valid(), form_publica.errors)

    def test_imagem_restrita_exige_autorizacao_no_servidor(self):
        imagem = self.criar_imagem(
            nivel_acesso=ImagemGaleria.NivelAcesso.RESTRITO,
        )

        pagina_visitante = self.client.get('/')
        resposta_visitante = self.client.get(reverse('imagem_galeria', args=[imagem.pk]))
        resposta_arquivo_visitante = self.client.get(imagem.imagem.url)
        self.assertNotIn(str(imagem.pk), str(pagina_visitante.context['galeria_json']))
        self.assertEqual(resposta_visitante.status_code, 404)
        self.assertEqual(resposta_arquivo_visitante.status_code, 404)

        membro = User.objects.create_user(username='assinante-imagem-teste')
        grupo, _ = Group.objects.get_or_create(name='assinantes')
        membro.groups.add(grupo)
        self.client.force_login(membro)
        resposta_assinante = self.client.get(reverse('imagem_galeria', args=[imagem.pk]))
        resposta_arquivo_assinante = self.client.get(imagem.imagem.url)
        self.assertEqual(resposta_assinante.status_code, 200)
        self.assertEqual(resposta_arquivo_assinante.status_code, 404)
        resposta_assinante.close()


class LocalidadesTests(TestCase):
    def setUp(self):
        self.categoria = CategoriaUniverso.objects.get(slug='localidades')

    def criar_registro(self, nome, **kwargs):
        dados = {
            'categoria': self.categoria,
            'nome': nome,
            'nivel_acesso': RegistroUniverso.NivelAcesso.DISPONIVEL,
            'publicado': True,
        }
        dados.update(kwargs)
        return RegistroUniverso.objects.create(**dados)

    def criar_documento(self, slug, titulo, **kwargs):
        dados = {
            'slug': slug,
            'categoria': Documento.Categoria.DOCUMENTOS,
            'tipo': 'Documento',
            'titulo': titulo,
            'identificacao': slug.upper(),
            'classificacao': Documento.Classificacao.PUBLICA,
            'publicado': True,
        }
        dados.update(kwargs)
        return Documento.objects.create(**dados)

    def criar_assinante(self):
        usuario = User.objects.create_user(username='membro-localidades')
        grupo, _ = Group.objects.get_or_create(name='assinantes')
        usuario.groups.add(grupo)
        self.client.force_login(usuario)
        return usuario

    def test_visitante_recebe_apenas_cartao_generico_para_localidade_restrita(self):
        registro_restrito = self.criar_registro(
            'REGISTRO_RESTRITO_BASE_TESTE',
            nivel_acesso=RegistroUniverso.NivelAcesso.RESTRITO,
        )
        localidade = self.criar_registro(
            'IDENTIFICADOR_PRIVADO_TESTE',
            descricao='DESCRICAO_PRIVADA_TESTE',
            nivel_acesso=RegistroUniverso.NivelAcesso.RESTRITO,
        )
        documento = self.criar_documento(
            'documento-privado-teste', 'TITULO_DOCUMENTO_PRIVADO_TESTE',
            nivel_acesso=Documento.NivelAcesso.RESTRITO,
            classificacao=Documento.Classificacao.RESTRITA,
        )
        localidade.documentos.add(documento)
        localidade.imagem.save(
            'imagem-privada-teste.jpg',
            SimpleUploadedFile('imagem-privada-teste.jpg', b'privado'),
            save=True,
        )
        self.addCleanup(localidade.imagem.delete, save=False)

        response = self.client.get('/')

        catalogo = next(
            item for item in response.context['catalogos_universo_json']
            if item['slug'] == 'localidades'
        )
        self.assertTrue(catalogo['tem_conteudo_exclusivo'])
        self.assertNotIn('quantidade_restrita', catalogo)
        self.assertNotIn(registro_restrito.nome, response.content.decode())
        self.assertNotIn(registro_restrito.nome, str(catalogo))
        resposta_json = str(catalogo)
        self.assertNotIn(localidade.nome, resposta_json)
        self.assertNotIn(localidade.descricao, resposta_json)
        self.assertNotIn(documento.titulo, resposta_json)
        self.assertNotIn('imagem-privada-teste.jpg', resposta_json)
        self.assertNotIn(documento.titulo, response.content.decode())
        self.assertEqual(registro_restrito.descricao, '')
        self.assertEqual(
            registro_restrito.nivel_acesso,
            RegistroUniverso.NivelAcesso.RESTRITO,
        )

    def test_membro_do_grupo_assinantes_recebe_registro_restrito_completo(self):
        self.criar_assinante()
        registro_restrito = self.criar_registro(
            'REGISTRO_RESTRITO_BASE_AUTORIZADO',
            nivel_acesso=RegistroUniverso.NivelAcesso.RESTRITO,
        )
        localidade = self.criar_registro(
            'REGISTRO_RESTRITO_AUTORIZADO',
            descricao='Descricao completa autorizada.',
            nivel_acesso=RegistroUniverso.NivelAcesso.RESTRITO,
        )
        documento = self.criar_documento(
            'documento-autorizado-teste', 'Documento autorizado',
            nivel_acesso=Documento.NivelAcesso.RESTRITO,
            classificacao=Documento.Classificacao.RESTRITA,
        )
        localidade.documentos.add(documento)
        localidade.imagem.save(
            'imagem-autorizada-teste.jpg',
            SimpleUploadedFile('imagem-autorizada-teste.jpg', b'privado'),
            save=True,
        )
        self.addCleanup(localidade.imagem.delete, save=False)

        response = self.client.get('/')

        catalogo = next(
            item for item in response.context['catalogos_universo_json']
            if item['slug'] == 'localidades'
        )
        registro = next(
            item for item in catalogo['registros']
            if item['id'] == registro_restrito.pk
        )
        self.assertEqual(registro['nome'], registro_restrito.nome)
        self.assertEqual(registro['tipo'], 'restrito')
        registro_completo = next(
            item for item in catalogo['registros'] if item['id'] == localidade.pk
        )
        self.assertEqual(registro_completo['descricao'], localidade.descricao)
        self.assertTrue(registro_completo['imagem_url'])
        self.assertEqual(registro_completo['documentos'][0]['id'], documento.pk)

    def test_imagens_publicas_e_restritas_respeitam_autorizacao_do_servidor(self):
        publico = self.criar_registro('Localidade pública com imagem')
        restrito = self.criar_registro(
            'Localidade restrita com imagem',
            nivel_acesso=RegistroUniverso.NivelAcesso.RESTRITO,
        )
        for registro, filename in ((publico, 'publica.jpg'), (restrito, 'restrita.jpg')):
            registro.imagem.save(
                filename,
                SimpleUploadedFile(filename, b'conteudo-de-teste', content_type='image/jpeg'),
                save=True,
            )
            self.addCleanup(registro.imagem.delete, save=False)

        url_publica = reverse('imagem_localidade', args=(publico.pk,))
        url_restrita = reverse('imagem_localidade', args=(restrito.pk,))
        resposta_publica = self.client.get(url_publica)
        self.assertEqual(resposta_publica.status_code, 200)
        resposta_publica.close()
        self.assertEqual(self.client.get(url_restrita).status_code, 404)

        User.objects.create_user(username='membro-sem-assinatura')
        self.client.force_login(User.objects.get(username='membro-sem-assinatura'))
        self.assertEqual(self.client.get(url_restrita).status_code, 404)

        self.criar_assinante()
        resposta_autorizada = self.client.get(url_restrita)
        self.assertEqual(resposta_autorizada.status_code, 200)
        self.assertEqual(resposta_autorizada['Cache-Control'], 'private, no-store')
        resposta_autorizada.close()

    def test_documentos_relacionados_reutilizam_documento_e_respeitam_acesso(self):
        localidade = self.criar_registro('Localidade com documentos')
        documento_publico = self.criar_documento(
            'documento-relacionado-publico', 'Documento relacionado público'
        )
        documento_restrito = self.criar_documento(
            'documento-relacionado-restrito',
            'Documento relacionado restrito',
            nivel_acesso=Documento.NivelAcesso.RESTRITO,
            classificacao=Documento.Classificacao.RESTRITA,
        )
        localidade.documentos.add(documento_publico, documento_restrito)

        resposta_visitante = self.client.get('/')
        catalogo_visitante = next(
            item for item in resposta_visitante.context['catalogos_universo_json']
            if item['slug'] == 'localidades'
        )
        registro_visitante = next(
            item for item in catalogo_visitante['registros']
            if item['id'] == localidade.pk
        )
        self.assertEqual(
            [item['id'] for item in registro_visitante['documentos']],
            [documento_publico.pk],
        )
        self.assertNotIn(
            documento_restrito.pk,
            [item['id'] for item in resposta_visitante.context['documentos_json']],
        )
        self.assertNotContains(resposta_visitante, documento_restrito.titulo)

        self.criar_assinante()
        resposta_assinante = self.client.get('/')
        catalogo_assinante = next(
            item for item in resposta_assinante.context['catalogos_universo_json']
            if item['slug'] == 'localidades'
        )
        registro_assinante = next(
            item for item in catalogo_assinante['registros']
            if item['id'] == localidade.pk
        )
        self.assertCountEqual(
            [item['id'] for item in registro_assinante['documentos']],
            [documento_publico.pk, documento_restrito.pk],
        )

    def test_registros_de_localidades_existentes_sao_preservados(self):
        nomes = set(self.categoria.registros.values_list('nome', flat=True))
        self.assertTrue(any('Verm' in nome for nome in nomes))
        self.assertEqual(len(nomes), 3)
        self.assertFalse(
            self.categoria.registros.exclude(
                nivel_acesso=RegistroUniverso.NivelAcesso.DISPONIVEL,
            ).exists()
        )


class PersonagensTests(TestCase):
    def setUp(self):
        self.categoria = CategoriaUniverso.objects.get(slug='personagens')

    def criar_personagem(self, nome, **kwargs):
        dados = {
            'categoria': self.categoria,
            'nome': nome,
            'nivel_acesso': RegistroUniverso.NivelAcesso.DISPONIVEL,
            'ficha_disponivel': True,
            'publicado': True,
        }
        dados.update(kwargs)
        return RegistroUniverso.objects.create(**dados)

    def criar_assinante(self):
        usuario = User.objects.create_user(username='assinante-personagens')
        grupo, _ = Group.objects.get_or_create(name='assinantes')
        usuario.groups.add(grupo)
        self.client.force_login(usuario)

    def test_fichas_publicadas_incluem_somente_atributos_cadastrados(self):
        personagem = self.criar_personagem(
            'Personagem público de teste',
            descricao='Apresentação pública cadastrada.',
        )
        atributos = [
            AtributoPersonagem.objects.create(
                registro=personagem,
                campo=campo,
                valor=valor,
                ordem=ordem,
            )
            for ordem, campo, valor in (
                (1, 'Idade', 'Informação de teste.'),
                (2, 'Altura', 'Informação fornecida no Admin.'),
                (3, 'Ocupação', 'Informação opcional.'),
            )
        ]

        response = self.client.get('/')
        catalogo = next(
            item for item in response.context['catalogos_universo_json']
            if item['slug'] == 'personagens'
        )
        registros = catalogo['registros']
        self.assertEqual(registros[0]['id'], personagem.pk)
        self.assertEqual(registros[0]['nome'], personagem.nome)
        self.assertEqual(registros[0]['descricao'], personagem.descricao)
        self.assertEqual(
            registros[0]['informacoes_cadastrais'],
            [
                {'campo': atributo.campo, 'valor': atributo.valor}
                for atributo in atributos
            ],
        )
        self.assertContains(response, 'Novos arquivos sendo preparados')

    def test_ficha_sem_imagem_e_sem_atributos_tem_dados_vazios(self):
        personagem = self.criar_personagem('Personagem sem imagem cadastrada')

        response = self.client.get('/')
        catalogo = next(
            item for item in response.context['catalogos_universo_json']
            if item['slug'] == 'personagens'
        )
        registro = next(
            item for item in catalogo['registros']
            if item['id'] == personagem.pk
        )
        self.assertEqual(registro['imagem_url'], '')
        self.assertEqual(registro['informacoes_cadastrais'], [])
        self.assertEqual(registro['descricao'], '')

    def test_ficha_indisponivel_nao_envia_identificadores_nem_dados_privados(self):
        personagem = self.criar_personagem(
            'SEGREDO_NOME_INTERNO_PERSONAGEM',
            descricao='SEGREDO_DESCRICAO_PERSONAGEM',
            ficha_disponivel=False,
            texto_alternativo='SEGREDO_ALT_PERSONAGEM',
        )
        personagem.imagem.save(
            'retrato-oculto-teste.jpg',
            SimpleUploadedFile('retrato-oculto-teste.jpg', b'imagem-privada'),
            save=True,
        )
        self.addCleanup(personagem.imagem.delete, save=False)
        AtributoPersonagem.objects.create(
            registro=personagem,
            campo='SEGREDO_CAMPO',
            valor='SEGREDO_VALOR',
        )

        response = self.client.get('/')
        catalogo = next(
            item for item in response.context['catalogos_universo_json']
            if item['slug'] == 'personagens'
        )
        arquivo = next(
            item for item in catalogo['registros']
            if item == {'ficha_disponivel': False}
        )
        self.assertEqual(arquivo, {'ficha_disponivel': False})
        conteudo = response.content.decode()
        for segredo in (
            personagem.nome,
            personagem.descricao,
            personagem.texto_alternativo,
            'retrato-oculto-teste.jpg',
            'SEGREDO_CAMPO',
            'SEGREDO_VALOR',
        ):
            self.assertNotIn(segredo, conteudo)
        self.assertEqual(
            self.client.get(reverse('imagem_personagem', args=(personagem.pk,))).status_code,
            404,
        )
        self.assertContains(response, 'ARQUIVO CORROMPIDO')
        self.assertContains(response, 'ARQUIVO NÃO IDENTIFICADO')

    def test_personagens_disponiveis_precedem_arquivos_nao_identificados(self):
        self.criar_personagem('Z Personagem disponível')
        self.criar_personagem('A identidade não revelada', ficha_disponivel=False)

        response = self.client.get('/')
        catalogo = next(
            item for item in response.context['catalogos_universo_json']
            if item['slug'] == 'personagens'
        )
        self.assertEqual(catalogo['registros'][0]['nome'], 'Z Personagem disponível')
        self.assertEqual(catalogo['registros'][1], {'ficha_disponivel': False})

    def test_acesso_restrito_exige_grupo_assinantes(self):
        personagem = self.criar_personagem(
            'Personagem reservado',
            descricao='Descrição reservada.',
            nivel_acesso=RegistroUniverso.NivelAcesso.RESTRITO,
        )

        resposta_visitante = self.client.get('/')
        catalogo_visitante = next(
            item for item in resposta_visitante.context['catalogos_universo_json']
            if item['slug'] == 'personagens'
        )
        self.assertEqual(catalogo_visitante['registros'], [])
        self.assertTrue(catalogo_visitante['tem_conteudo_exclusivo'])
        self.assertNotContains(resposta_visitante, personagem.nome)

        self.criar_assinante()
        resposta_assinante = self.client.get('/')
        catalogo_assinante = next(
            item for item in resposta_assinante.context['catalogos_universo_json']
            if item['slug'] == 'personagens'
        )
        self.assertEqual(catalogo_assinante['registros'][0]['nome'], personagem.nome)

    def test_imagem_de_personagem_exige_publicacao_ficha_disponivel_e_acesso(self):
        personagem = self.criar_personagem('Personagem com retrato')
        personagem.imagem.save(
            'retrato-publico-personagem.jpg',
            SimpleUploadedFile('retrato-publico-personagem.jpg', b'imagem-teste'),
            save=True,
        )
        self.addCleanup(personagem.imagem.delete, save=False)
        url = reverse('imagem_personagem', args=(personagem.pk,))
        resposta = self.client.get(url)
        self.assertEqual(resposta.status_code, 200)
        resposta.close()

        personagem.ficha_disponivel = False
        personagem.save(update_fields=('ficha_disponivel',))
        self.assertEqual(self.client.get(url).status_code, 404)

        personagem.ficha_disponivel = True
        personagem.nivel_acesso = RegistroUniverso.NivelAcesso.RESTRITO
        personagem.save(update_fields=('ficha_disponivel', 'nivel_acesso'))
        self.assertEqual(self.client.get(url).status_code, 404)
        self.criar_assinante()
        resposta_autorizada = self.client.get(url)
        self.assertEqual(resposta_autorizada.status_code, 200)
        self.assertEqual(resposta_autorizada['Cache-Control'], 'private, no-store')
        resposta_autorizada.close()

    def test_atributos_nao_podem_ser_associados_a_localidades(self):
        categoria_localidades = CategoriaUniverso.objects.get(slug='localidades')
        localidade = RegistroUniverso.objects.create(
            categoria=categoria_localidades,
            nome='Localidade de validação',
            nivel_acesso=RegistroUniverso.NivelAcesso.DISPONIVEL,
            publicado=True,
        )
        atributo = AtributoPersonagem(
            registro=localidade,
            campo='Idade',
            valor='Valor de teste',
        )
        with self.assertRaises(ValidationError):
            atributo.full_clean()

    def test_admin_exibe_campos_e_atributos_somente_na_edicao_de_personagens(self):
        superusuario = User.objects.create_superuser(
            username='admin-personagens',
            email='admin@example.invalid',
            password='local-test-password',
        )
        self.client.force_login(superusuario)
        personagem = self.criar_personagem('Personagem do painel')
        registro_personagem = self.client.get(
            reverse('admin:inicio_registrouniverso_change', args=(personagem.pk,))
        )
        self.assertEqual(registro_personagem.status_code, 200)
        self.assertContains(registro_personagem, 'ficha_disponivel')
        self.assertContains(registro_personagem, 'informacoes_cadastrais')

        localidade = RegistroUniverso.objects.get(nome__icontains='Verm')
        registro_localidade = self.client.get(
            reverse('admin:inicio_registrouniverso_change', args=(localidade.pk,))
        )
        self.assertEqual(registro_localidade.status_code, 200)
        self.assertNotContains(registro_localidade, 'ficha_disponivel')
        self.assertNotContains(registro_localidade, 'informacoes_cadastrais')


class EntidadesTests(TestCase):
    def setUp(self):
        self.categoria = CategoriaUniverso.objects.get(slug='entidades')

    def criar_entidade(self, nome='Entidade de teste', **kwargs):
        dados = {
            'categoria': self.categoria,
            'nome': nome,
            'nivel_acesso': RegistroUniverso.NivelAcesso.DISPONIVEL,
            'ficha_disponivel': True,
            'publicado': True,
        }
        dados.update(kwargs)
        return RegistroUniverso.objects.create(**dados)

    def criar_documento(self, slug, titulo, **kwargs):
        dados = {
            'slug': slug,
            'categoria': Documento.Categoria.REGISTROS,
            'tipo': 'Registro',
            'titulo': titulo,
            'identificacao': slug.upper(),
            'classificacao': Documento.Classificacao.PUBLICA,
            'publicado': True,
        }
        dados.update(kwargs)
        return Documento.objects.create(**dados)

    def criar_assinante(self):
        usuario = User.objects.create_user(username='assinante-entidades')
        grupo, _ = Group.objects.get_or_create(name='assinantes')
        usuario.groups.add(grupo)
        self.client.force_login(usuario)
        return usuario

    def test_catalogo_exibe_entidade_atributos_ordenados_e_documento_relacionado(self):
        entidade = self.criar_entidade(
            'Entidade pública de teste',
            codigo_catalogacao='ENT-TESTE-01',
            descricao='Descrição pública da entidade.',
        )
        AtributoEntidade.objects.create(
            registro=entidade, campo='Frequência', valor='Baixa', ordem=2
        )
        AtributoEntidade.objects.create(
            registro=entidade, campo='Classificação', valor='Instável', ordem=1
        )
        documento_publico = self.criar_documento(
            'relatorio-entidade-publico', 'Relatório público relacionado'
        )
        documento_restrito = self.criar_documento(
            'relatorio-entidade-restrito',
            'Relatório restrito relacionado',
            nivel_acesso=Documento.NivelAcesso.RESTRITO,
            classificacao=Documento.Classificacao.RESTRITA,
        )
        entidade.documentos.add(documento_publico, documento_restrito)

        resposta = self.client.get('/')
        catalogo = next(
            item for item in resposta.context['catalogos_universo_json']
            if item['slug'] == 'entidades'
        )
        registro = next(
            item for item in catalogo['registros'] if item['id'] == entidade.pk
        )

        self.assertEqual(registro['codigo_catalogacao'], 'ENT-TESTE-01')
        self.assertEqual(registro['descricao'], entidade.descricao)
        self.assertEqual(
            registro['informacoes_tecnicas'],
            [
                {'campo': 'Classificação', 'valor': 'Instável'},
                {'campo': 'Frequência', 'valor': 'Baixa'},
            ],
        )
        self.assertEqual(
            [item['id'] for item in registro['documentos']],
            [documento_publico.pk],
        )
        self.assertNotContains(resposta, documento_restrito.titulo)

    def test_relatorio_funciona_com_e_sem_imagem(self):
        sem_imagem = self.criar_entidade('Entidade sem evidência')
        com_imagem = self.criar_entidade(
            'Entidade com evidência', texto_alternativo='Evidência visual de teste'
        )
        com_imagem.imagem.save(
            'evidencia-entidade-teste.jpg',
            SimpleUploadedFile(
                'evidencia-entidade-teste.jpg', b'evidencia-teste',
                content_type='image/jpeg',
            ),
            save=True,
        )
        self.addCleanup(com_imagem.imagem.delete, save=False)

        resposta = self.client.get('/')
        catalogo = next(
            item for item in resposta.context['catalogos_universo_json']
            if item['slug'] == 'entidades'
        )
        registros = {item['id']: item for item in catalogo['registros']}
        self.assertEqual(registros[sem_imagem.pk]['imagem_url'], '')
        self.assertEqual(registros[com_imagem.pk]['imagem_alt'], 'Evidência visual de teste')
        url_imagem = registros[com_imagem.pk]['imagem_url']
        resposta_imagem = self.client.get(url_imagem)
        self.assertEqual(resposta_imagem.status_code, 200)
        resposta_imagem.close()

    def test_registro_nao_identificado_nao_envia_dados_privados_nem_imagem(self):
        entidade = self.criar_entidade(
            'SEGREDO_NOME_ENTIDADE',
            codigo_catalogacao='SEGREDO_CODIGO_ENTIDADE',
            descricao='SEGREDO_DESCRICAO_ENTIDADE',
            texto_alternativo='SEGREDO_ALT_ENTIDADE',
            ficha_disponivel=False,
        )
        entidade.imagem.save(
            'segredo-evidencia-entidade.jpg',
            SimpleUploadedFile('segredo-evidencia-entidade.jpg', b'segredo'),
            save=True,
        )
        self.addCleanup(entidade.imagem.delete, save=False)
        AtributoEntidade.objects.create(
            registro=entidade, campo='SEGREDO_CAMPO_ENTIDADE',
            valor='SEGREDO_VALOR_ENTIDADE',
        )
        documento = self.criar_documento(
            'documento-segredo-entidade', 'SEGREDO_DOCUMENTO_ENTIDADE',
            nivel_acesso=Documento.NivelAcesso.RESTRITO,
            classificacao=Documento.Classificacao.RESTRITA,
        )
        entidade.documentos.add(documento)

        resposta = self.client.get('/')
        catalogo = next(
            item for item in resposta.context['catalogos_universo_json']
            if item['slug'] == 'entidades'
        )
        registro = next(
            item for item in catalogo['registros']
            if item == {'ficha_disponivel': False}
        )
        self.assertEqual(registro, {'ficha_disponivel': False})
        conteudo = resposta.content.decode()
        for segredo in (
            entidade.nome, entidade.codigo_catalogacao, entidade.descricao,
            entidade.texto_alternativo, entidade.imagem.name,
            'SEGREDO_CAMPO_ENTIDADE', 'SEGREDO_VALOR_ENTIDADE', documento.titulo,
        ):
            self.assertNotIn(segredo, conteudo)
        self.assertEqual(
            self.client.get(reverse('imagem_entidade', args=(entidade.pk,))).status_code,
            404,
        )

    def test_visitante_assinante_e_staff_respeitam_restricao_independentemente_da_ficha(self):
        entidade = self.criar_entidade(
            'Entidade sob acesso restrito',
            codigo_catalogacao='ENT-RESTRITA',
            nivel_acesso=RegistroUniverso.NivelAcesso.RESTRITO,
        )
        resposta_visitante = self.client.get('/')
        catalogo_visitante = next(
            item for item in resposta_visitante.context['catalogos_universo_json']
            if item['slug'] == 'entidades'
        )
        self.assertEqual(catalogo_visitante['registros'], [])
        self.assertTrue(catalogo_visitante['tem_conteudo_exclusivo'])
        self.assertNotContains(resposta_visitante, entidade.nome)

        self.criar_assinante()
        resposta_assinante = self.client.get('/')
        catalogo_assinante = next(
            item for item in resposta_assinante.context['catalogos_universo_json']
            if item['slug'] == 'entidades'
        )
        self.assertEqual(catalogo_assinante['registros'][0]['nome'], entidade.nome)

        entidade.ficha_disponivel = False
        entidade.save(update_fields=('ficha_disponivel',))
        resposta_assinante = self.client.get('/')
        catalogo_assinante = next(
            item for item in resposta_assinante.context['catalogos_universo_json']
            if item['slug'] == 'entidades'
        )
        self.assertEqual(catalogo_assinante['registros'], [{'ficha_disponivel': False}])

        staff = User.objects.create_user(username='staff-entidades', is_staff=True)
        self.client.force_login(staff)
        resposta_staff = self.client.get('/')
        catalogo_staff = next(
            item for item in resposta_staff.context['catalogos_universo_json']
            if item['slug'] == 'entidades'
        )
        self.assertEqual(catalogo_staff['registros'], [{'ficha_disponivel': False}])

    def test_imagem_restrita_exige_publicacao_ficha_e_autorizacao(self):
        entidade = self.criar_entidade(
            'Entidade restrita com imagem',
            texto_alternativo='Imagem restrita',
            nivel_acesso=RegistroUniverso.NivelAcesso.RESTRITO,
        )
        entidade.imagem.save(
            'evidencia-restrita-entidade.jpg',
            SimpleUploadedFile('evidencia-restrita-entidade.jpg', b'privado'),
            save=True,
        )
        self.addCleanup(entidade.imagem.delete, save=False)
        url = reverse('imagem_entidade', args=(entidade.pk,))
        self.assertEqual(self.client.get(url).status_code, 404)

        self.criar_assinante()
        resposta = self.client.get(url)
        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(resposta['Cache-Control'], 'private, no-store')
        resposta.close()

        staff = User.objects.create_user(username='staff-imagem-entidade', is_staff=True)
        self.client.force_login(staff)
        resposta_staff = self.client.get(url)
        self.assertEqual(resposta_staff.status_code, 200)
        resposta_staff.close()

        self.client.force_login(User.objects.get(username='assinante-entidades'))
        entidade.ficha_disponivel = False
        entidade.save(update_fields=('ficha_disponivel',))
        self.assertEqual(self.client.get(url).status_code, 404)
        entidade.ficha_disponivel = True
        entidade.publicado = False
        entidade.save(update_fields=('ficha_disponivel', 'publicado'))
        self.assertEqual(self.client.get(url).status_code, 404)

    def test_admin_mostra_catalogacao_e_inline_somente_para_entidades(self):
        superusuario = User.objects.create_superuser(
            username='admin-entidades', email='admin@example.invalid',
            password='local-test-password',
        )
        self.client.force_login(superusuario)
        entidade = self.criar_entidade('Entidade do painel')
        resposta_entidade = self.client.get(
            reverse('admin:inicio_registrouniverso_change', args=(entidade.pk,))
        )
        self.assertEqual(resposta_entidade.status_code, 200)
        self.assertContains(resposta_entidade, 'codigo_catalogacao')
        self.assertContains(resposta_entidade, 'ficha_disponivel')
        self.assertContains(resposta_entidade, 'informacoes_entidade')
        self.assertNotContains(resposta_entidade, 'informacoes_cadastrais')

        personagem = RegistroUniverso.objects.create(
            categoria=CategoriaUniverso.objects.get(slug='personagens'),
            nome='Personagem para isolamento do Admin',
            nivel_acesso=RegistroUniverso.NivelAcesso.DISPONIVEL,
            ficha_disponivel=True,
            publicado=True,
        )
        resposta_personagem = self.client.get(
            reverse('admin:inicio_registrouniverso_change', args=(personagem.pk,))
        )
        self.assertContains(resposta_personagem, 'informacoes_cadastrais')
        self.assertNotContains(resposta_personagem, 'codigo_catalogacao')
        self.assertNotContains(resposta_personagem, 'informacoes_entidade')

        localidade = CategoriaUniverso.objects.get(slug='localidades').registros.first()
        resposta_localidade = self.client.get(
            reverse('admin:inicio_registrouniverso_change', args=(localidade.pk,))
        )
        self.assertNotContains(resposta_localidade, 'codigo_catalogacao')
        self.assertNotContains(resposta_localidade, 'informacoes_entidade')

    def test_atributos_de_entidade_nao_podem_ser_associados_a_outra_categoria(self):
        localidade = CategoriaUniverso.objects.get(slug='localidades').registros.first()
        atributo = AtributoEntidade(
            registro=localidade, campo='Campo inválido', valor='Valor inválido'
        )
        with self.assertRaises(ValidationError):
            atributo.full_clean()


class PaginaApoioTests(TestCase):
    def test_pagina_publica_de_apoio_abre_sem_login_e_apresenta_conteudo(self):
        resposta = self.client.get(reverse('apoie'))

        self.assertEqual(resposta.status_code, 200)
        self.assertContains(resposta, 'Apoie')
        self.assertContains(resposta, 'Como tudo')
        self.assertContains(resposta, 'Eduardo Drago')
        self.assertContains(resposta, 'Benefícios')
        self.assertContains(resposta, 'de Apoiador')
        self.assertContains(resposta, 'Destaque de Apoiador')
        self.assertContains(resposta, 'Capítulos antecipados')
        self.assertContains(resposta, 'Conteúdos exclusivos')
        self.assertContains(resposta, 'EM DESENVOLVIMENTO')
        for texto in (
            'O perfil do apoiador receberá um destaque especial, identificando sua participação e apoio à continuidade da Ilha de Morsépe.',
            'Os apoiadores poderão ter acesso aos novos capítulos antes de sua disponibilização pública.',
            'Materiais, registros e conteúdos especiais relacionados ao universo de Ilha de Morsépe, disponíveis exclusivamente para assinantes.',
            'Apoiadores poderão enviar ideias e sugestões para novos personagens, entidades, localidades e acontecimentos. Essas contribuições poderão servir de inspiração para o desenvolvimento do universo, mantendo a coerência da história e a decisão criativa final com o autor.',
            'Espaços de conversa e discussões especiais para que os apoiadores possam compartilhar teorias, opiniões, ideias e conversar mais diretamente sobre o universo de Ilha de Morsépe.',
            'Possibilidades de participação em atividades relacionadas à produção da obra, incluindo arte, escrita e desenvolvimento. Essas oportunidades dependerão das necessidades do projeto e serão organizadas conforme a Ilha crescer.',
            'Experiências especiais e materiais adicionais relacionados ao universo da Ilha, desenvolvidos para ampliar a interação dos apoiadores com a obra.',
        ):
            self.assertContains(resposta, texto)
        self.assertContains(resposta, 'DISPONÍVEL NO FUTURO PRÓXIMO')
        self.assertContains(
            resposta,
            'Após a confirmação da contribuição, os benefícios de Apoiador ficam ativos por 30 dias.',
        )
        self.assertContains(resposta, 'Participação na construção da Ilha')
        self.assertEqual(resposta.content.count(b'class="apoie-plano-toggle"'), 4)
        self.assertEqual(resposta.content.count(b'aria-expanded="false"'), 6)
        self.assertContains(resposta, 'O sistema de contribuição estará disponível em breve.')
        self.assertNotContains(resposta, '<form')
        self.assertNotContains(resposta, 'QR Code')

    def test_home_inclui_acesso_a_pagina_de_apoio(self):
        resposta = self.client.get(reverse('home'))

        self.assertEqual(resposta.status_code, 200)
        self.assertContains(resposta, 'href="/apoie/"')

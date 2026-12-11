from django.core.exceptions import ValidationError
from django.db import models

from .storage import PrivateUniverseImageStorage, universo_image_upload_path


class CategoriaUniverso(models.Model):
    slug = models.SlugField(max_length=80, unique=True)
    titulo = models.CharField(max_length=120)
    descricao = models.TextField()
    # Textos do cartão da categoria, usados na seção pública do Universo.
    subtitulo_indice = models.CharField(max_length=120, blank=True, default='')
    texto_apresentacao = models.TextField(blank=True, default='')
    ordem = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ('ordem', 'titulo')
        verbose_name = 'categoria do universo'
        verbose_name_plural = 'categorias do universo'

    def __str__(self):
        return self.titulo


class RegistroUniverso(models.Model):
    class StatusInvestigativo(models.TextChoices):
        INVESTIGADO = 'investigado', 'Investigado'

    class NivelAcesso(models.TextChoices):
        DISPONIVEL = 'disponivel', 'Disponível'
        RESTRITO = 'restrito', 'Restrito'

    categoria = models.ForeignKey(
        CategoriaUniverso,
        on_delete=models.PROTECT,
        related_name='registros',
    )
    nome = models.CharField(max_length=160)
    descricao = models.TextField(blank=True, default='')
    codigo_catalogacao = models.CharField(
        max_length=40,
        blank=True,
        default='',
        verbose_name='código de catalogação',
    )
    imagem = models.ImageField(
        upload_to=universo_image_upload_path,
        storage=PrivateUniverseImageStorage(),
        blank=True,
        verbose_name='imagem principal',
    )
    texto_alternativo = models.CharField(
        max_length=255,
        blank=True,
        default='',
        verbose_name='texto alternativo da imagem',
    )
    ficha_disponivel = models.BooleanField(
        default=False,
        verbose_name='ficha disponível',
        help_text=(
            'Desative para exibir somente um arquivo não identificado, sem enviar '
            'os dados deste registro ao público.'
        ),
    )
    documentos = models.ManyToManyField(
        'Documento',
        blank=True,
        related_name='registros_universo',
        verbose_name='documentos relacionados',
    )
    status_investigativo = models.CharField(
        max_length=20,
        choices=StatusInvestigativo.choices,
        blank=True,
        default='',
    )
    nivel_acesso = models.CharField(
        max_length=20,
        choices=NivelAcesso.choices,
    )
    ordem = models.PositiveIntegerField(default=0)
    publicado = models.BooleanField(default=False)

    class Meta:
        ordering = ('categoria__ordem', 'ordem', 'nome')
        verbose_name = 'registro do universo'
        verbose_name_plural = 'registros do universo'

    def clean(self):
        super().clean()
        if self.imagem and not self.texto_alternativo.strip():
            raise ValidationError({
                'texto_alternativo': 'Informe o texto alternativo quando houver uma imagem.'
            })

    def __str__(self):
        return self.nome


class AtributoPersonagem(models.Model):
    registro = models.ForeignKey(
        RegistroUniverso,
        on_delete=models.CASCADE,
        related_name='informacoes_cadastrais',
        verbose_name='personagem',
    )
    campo = models.CharField(max_length=100, verbose_name='informação')
    valor = models.TextField(verbose_name='valor')
    ordem = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ('ordem', 'pk')
        verbose_name = 'informação cadastral do personagem'
        verbose_name_plural = 'informações cadastrais do personagem'

    def clean(self):
        super().clean()
        if self.registro_id and self.registro.categoria.slug != 'personagens':
            raise ValidationError({
                'registro': 'As informações cadastrais só podem pertencer a personagens.'
            })

    def __str__(self):
        return f'{self.campo}: {self.valor[:60]}'


class AtributoEntidade(models.Model):
    registro = models.ForeignKey(
        RegistroUniverso,
        on_delete=models.CASCADE,
        related_name='informacoes_entidade',
        verbose_name='entidade',
    )
    campo = models.CharField(max_length=100, verbose_name='campo/rótulo')
    valor = models.TextField(verbose_name='valor')
    ordem = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ('ordem', 'pk')
        verbose_name = 'atributo de entidade'
        verbose_name_plural = 'atributos de entidade'

    def clean(self):
        super().clean()
        if self.registro_id and self.registro.categoria.slug != 'entidades':
            raise ValidationError({
                'registro': 'Os atributos só podem pertencer a registros de ENTIDADES.'
            })

    def __str__(self):
        return f'{self.campo}: {self.valor[:60]}'


class ConteudoPublicavel(models.Model):
    class NivelAcesso(models.TextChoices):
        DISPONIVEL = 'disponivel', 'Dispon\u00edvel'
        RESTRITO = 'restrito', 'Restrito'

    ordem = models.PositiveIntegerField(default=0)
    publicado = models.BooleanField(default=False)
    nivel_acesso = models.CharField(
        max_length=20,
        choices=NivelAcesso.choices,
        default=NivelAcesso.DISPONIVEL,
    )

    class Meta:
        abstract = True


class Capitulo(ConteudoPublicavel):
    class Formato(models.TextChoices):
        QUADRINHOS = 'quadrinhos', 'Quadrinhos'
        LITERATURA = 'literatura', 'Literatura'

    formato = models.CharField(max_length=20, choices=Formato.choices)
    numero = models.PositiveIntegerField()
    titulo = models.CharField(max_length=200)
    resumo = models.TextField(blank=True, default='')
    conteudo_html = models.TextField(blank=True, default='')

    class Meta:
        ordering = ('formato', 'ordem', 'numero')
        constraints = [
            models.UniqueConstraint(
                fields=('formato', 'numero'),
                name='inicio_capitulo_formato_numero_unico',
            ),
        ]
        verbose_name = 'cap\u00edtulo'
        verbose_name_plural = 'cap\u00edtulos'

    def __str__(self):
        return f'{self.formato} {self.numero:02d} - {self.titulo}'


class BlocoCapitulo(models.Model):
    class Tipo(models.TextChoices):
        PARAGRAFO = 'paragrafo', 'Paragrafo'
        SUBTITULO = 'subtitulo', 'Subtitulo'

    capitulo = models.ForeignKey(
        Capitulo,
        on_delete=models.CASCADE,
        related_name='blocos',
    )
    ordem = models.PositiveIntegerField(default=0)
    tipo = models.CharField(max_length=20, choices=Tipo.choices, default=Tipo.PARAGRAFO)
    texto = models.TextField()
    trecho_italico = models.CharField(max_length=500, blank=True, default='')

    class Meta:
        ordering = ('ordem', 'pk')
        verbose_name = 'bloco de capitulo'
        verbose_name_plural = 'blocos do capitulo'

    def __str__(self):
        return f'{self.capitulo} - {self.ordem}'


class Documento(ConteudoPublicavel):
    class Categoria(models.TextChoices):
        RELATORIOS = 'relatorios', 'Relat\u00f3rios'
        DOCUMENTOS = 'documentos', 'Documentos'
        REGISTROS = 'registros', 'Registros'
        CLASSIFICADOS = 'classificados', 'Classificados'

    class Classificacao(models.TextChoices):
        PUBLICA = 'publica', 'P\u00fablica'
        RESTRITA = 'restrita', 'Restrita'

    slug = models.SlugField(max_length=120, unique=True)
    categoria = models.CharField(max_length=20, choices=Categoria.choices)
    tipo = models.CharField(max_length=80)
    titulo = models.CharField(max_length=200)
    resumo = models.TextField(blank=True, default='')
    identificacao = models.CharField(max_length=80)
    data_referencia = models.CharField(max_length=80, default='N\u00c3O DEFINIDA')
    classificacao = models.CharField(max_length=20, choices=Classificacao.choices)
    descricao_leitura = models.TextField(blank=True, default='')
    descricao_assinantes = models.TextField(blank=True, default='')

    class Meta:
        ordering = ('categoria', 'ordem', 'titulo')
        verbose_name = 'documento'
        verbose_name_plural = 'documentos'

    def __str__(self):
        return self.titulo


class CategoriaGaleria(models.Model):
    slug = models.SlugField(max_length=80, unique=True)
    titulo = models.CharField(max_length=120)
    ordem = models.PositiveIntegerField(default=0)
    mensagem_vazia_titulo = models.CharField(max_length=160)
    mensagem_vazia = models.TextField()

    class Meta:
        ordering = ('ordem', 'titulo')
        verbose_name = 'categoria da galeria'
        verbose_name_plural = 'categorias da galeria'

    def __str__(self):
        return self.titulo


class ImagemGaleria(ConteudoPublicavel):
    categoria = models.ForeignKey(
        CategoriaGaleria,
        on_delete=models.PROTECT,
        related_name='imagens',
    )
    imagem = models.ImageField(upload_to='galeria/', blank=True)
    imagem_estatica = models.CharField(max_length=255, blank=True, default='')
    texto_alternativo = models.CharField(max_length=255)
    identificacao = models.CharField(max_length=80)
    titulo = models.CharField(max_length=160)
    descricao = models.TextField(blank=True, default='')

    class Meta:
        ordering = ('categoria__ordem', 'ordem', 'identificacao')
        verbose_name = 'imagem da galeria'
        verbose_name_plural = 'imagens da galeria'

    def __str__(self):
        return self.titulo

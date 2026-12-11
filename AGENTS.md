# AGENTS.md — Ilha de Morsépe

## 1. Identidade do projeto

Ilha de Morsépe é um projeto autoral de horror e investigação, desenvolvido nos formatos de quadrinhos/mangá digital e novel/literatura ilustrada.

O site é a plataforma oficial do projeto, destinada a apresentar o universo aos leitores, publicar capítulos e futuramente oferecer conteúdos exclusivos para assinantes.

A identidade visual é sombria, gótica e editorial:

- Fundo quase preto.
- Tons de marfim e cinza.
- Vermelho escuro como cor de destaque.
- Tipografia Cinzel e Inter.
- Atmosfera de horror, mistério e investigação.

Não substituir a identidade visual ou as artes originais por imagens genéricas ou geradas por IA.

## 2. Tecnologias

- Frontend: HTML, CSS e JavaScript.
- Backend: Python e Django.
- Banco de dados local: SQLite.
- Hospedagem: Render.
- Repositório: GitHub.

O projeto está hospedado em:
https://ilha-de-morsepe.onrender.com

Repositório:
https://github.com/MatteosComunna/ilha-de-morsepe

## 3. Estrutura do site

O site é uma página única com rolagem vertical e navegação por âncoras.

Seções existentes:

- Página inicial.
- A OBRA.
- UNIVERSO.
- CAPÍTULOS.
- ARQUIVOS.
- GALERIA.

Não transformar a navegação em páginas separadas sem autorização.

## 4. Leitor de capítulos

Os capítulos 1 a 8 já estão implementados.

Cada capítulo possui seu próprio arquivo JavaScript, localizado em:

inicio/static/inicio/capitulos/

Arquivos:

- capitulo-01.js
- capitulo-02.js
- capitulo-03.js
- capitulo-04.js
- capitulo-05.js
- capitulo-06.js
- capitulo-07.js
- capitulo-08.js

Os arquivos exportam conteúdo HTML e são importados pelo home.html.

O leitor possui:

- Navegação entre capítulos.
- Botão de retorno.
- Indicador numérico.
- Barra de progresso.

Não quebrar a estrutura existente ao adicionar novos capítulos.

### Ideia futura: capítulo 9

O capítulo 9 ainda está em desenvolvimento.

Existe a ideia de publicá-lo mesmo inacabado, terminando com uma brincadeira:

"Opa, perai o capitulo ainda não carregou? Vamos tentar de novo"

Abaixo:
"carregando..."

Os três pontos devem ter animação real.

Depois:
"Talvez se voce ser um assinante carregue mais rapido..."

Essa funcionalidade ainda NÃO foi implementada.

## 5. Seção UNIVERSO

O catálogo possui três categorias:

- Localidades.
- Personagens.
- Entidades.

Localidades cadastradas:

- Vermênia — INVESTIGADO.
- Hospedaria / Pub da Lívia — INVESTIGADO.
- Vila Pelicanos — INVESTIGADO.
- Um registro de localidade com acesso restrito, sem identificação pública.

O registro de localidade restrito deve permanecer associado à futura área de assinantes, sem exposição de sua identidade ou detalhes narrativos.

O capítulo 9 ainda está em desenvolvimento. Não inventar informações, acontecimentos ou detalhes sobre a hospedaria.

As categorias Personagens e Entidades ainda estão em desenvolvimento.

## 6. Seção ARQUIVOS

Possui as categorias:

- RELATÓRIOS.
- DOCUMENTOS.
- REGISTROS.
- CLASSIFICADOS.

Já existem oito documentos de exemplo, com sistema de visualização e botão de retorno.

Preservar o funcionamento atual.

## 7. Seção GALERIA

Possui as categorias:

- ILUSTRAÇÕES.
- PERSONAGENS.
- CRIATURAS.
- CENÁRIOS.

Já existem duas imagens cadastradas.

O visualizador possui:

- Ampliação de imagens.
- Legendas.
- Contador.
- Navegação entre imagens.
- Fechamento por botão, clique externo e tecla ESC.

Preservar o funcionamento atual.

## 8. Regras importantes de desenvolvimento

- Antes de alterar qualquer coisa, analisar a implementação existente.
- Não presumir que arquivos ou funcionalidades não existem sem verificar.
- Não reescrever funcionalidades inteiras quando uma pequena alteração resolver.
- Não apagar código ou arquivos sem autorização.
- Não alterar o conteúdo narrativo ou criar lore por conta própria.
- Não modificar decisões visuais já aprovadas sem autorização.
- Não implementar ideias futuras sem solicitação.
- Não adicionar dependências ou extensões desnecessárias.
- Priorizar soluções gratuitas e leves.
- Preservar compatibilidade com a estrutura Django atual.

## 9. Forma de trabalho

O desenvolvedor está aprendendo programação.

As orientações devem ser:

- Claras e didáticas.
- Uma etapa por vez.
- Com indicação exata do arquivo e local da alteração.
- Sem despejar muitas instruções de uma vez.
- Aguardar confirmação ou resultado antes de avançar.

Antes de executar mudanças grandes, explicar o que será alterado e por quê.

Nunca presumir que uma alteração foi testada ou publicada sem confirmação.

## 10. Estado atual

O site já está publicado e acessível pela internet.

O projeto possui funcionalidades implementadas e testadas nas seções descritas acima.

O favicon provisório está em:

inicio/static/ICON-LOGO.png

Referência no HTML:

<link rel="icon" type="image/png" href="/static/ICON-LOGO.png">

O desenvolvimento deve continuar a partir da estrutura existente, sem reconstruir o projeto do zero.

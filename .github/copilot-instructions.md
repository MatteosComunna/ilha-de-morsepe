# Instruções para o Copilot — Ilha de Morsépe

## Contexto do projeto

- O projeto usa Python e Django, com HTML, CSS e JavaScript no frontend. As dependências Python estão em `requirements.txt`; não há um fluxo de frontend baseado em Node definido aqui.
- `config/settings.py` configura o Django e os arquivos estáticos. `config/urls.py` encaminha as rotas para os apps `inicio` e `contas`.
- A página principal é uma página única em `inicio/templates/inicio/home.html`, com navegação por âncoras. Os dados apresentados vêm de `inicio/views.py` e dos modelos existentes; não transforme a navegação em páginas separadas sem solicitação.
- O CSS principal do site está em `inicio/static/inicio/style.css`. Os templates da área de membros ficam em `contas/templates/contas/`, compartilham `base.html` e referenciam `contas/contas.css`. Verifique as referências e a resolução de arquivos estáticos antes de criar ou alterar estilos.
- A lógica interativa da home está em um módulo JavaScript embutido em `home.html`. Os arquivos específicos dos capítulos estão em `inicio/static/inicio/capitulos/`. Inspecione as importações e os pontos de integração antes de modificar o leitor.
- O site tem navegação entre seções, catálogos, capítulos, arquivos, galeria e área de membros. Preserve os fluxos existentes e confira os testes e o código correspondentes à área afetada.

## Antes de alterar o código

1. Leia os arquivos relacionados e rastreie como a funcionalidade atual é renderizada e utilizada: views, modelos, URLs, templates, CSS, JavaScript, configurações e dependências, conforme o escopo.
2. Pesquise regras CSS, componentes, helpers e comportamentos já existentes. Reutilize-os; não duplique estilos, componentes ou funcionalidades.
3. Faça a menor alteração que atenda ao pedido. Trabalhe somente no escopo solicitado e não substitua uma solução existente sem necessidade clara.
4. Preserve os conteúdos narrativos, as artes originais, a identidade visual aprovada e a compatibilidade com a estrutura Django. Não invente lore, não use imagens genéricas ou geradas por IA e não implemente ideias futuras sem autorização.
5. Não adicione dependências, não apague arquivos e não altere dados, configurações, publicação ou outras áreas sem necessidade para a tarefa e autorização apropriada.

## Identidade visual e interface

- Preserve a atmosfera sombria, gótica e editorial: fundo quase preto, marfim e cinza, vermelho escuro como destaque e tipografias Cinzel e Inter.
- Respeite os estilos, layouts responsivos e interações já aprovados. Evite substituir artes ou redesenhar seções fora do pedido.
- Ao alterar a interface, inspecione a página no navegador integrado. Reutilize a página compartilhada quando possível; se necessário, abra a página local do projeto.
- Confira visualmente a área alterada em desktop e em uma largura móvel representativa. Capture screenshots nos dois tamanhos e examine o conteúdo, alinhamento, espaçamento, legibilidade, imagens e comportamento responsivo.
- Exercite as interações relevantes à alteração. Corrija problemas visuais ou funcionais introduzidos pela mudança antes de concluir; registre problemas preexistentes e fora do escopo em vez de alterá-los sem autorização.

## Testes e conclusão

- Execute as verificações Django apropriadas, no mínimo `python manage.py check` para mudanças de código Django. Rode os testes existentes relacionados à alteração, por exemplo `python manage.py test` ou o módulo de testes específico.
- Para alterações em templates, estilos ou JavaScript, complemente os testes aplicáveis com inspeção visual no navegador e verificação das interações afetadas. Não trate apenas uma renderização HTTP ou uma inspeção do HTML como validação visual.
- Não declare a tarefa concluída sem verificar o resultado e informar com precisão o que foi e o que não foi testado. Não afirme que algo foi publicado ou implantado sem confirmação.
- Ao concluir, explique resumidamente quais arquivos e comportamentos foram alterados e quais testes e verificações visuais foram realizados. Se algum teste ou captura não puder ser feito, diga isso claramente.

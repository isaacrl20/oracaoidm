# Tempo de Oração

Cronômetro de oração com **React Native (Expo)** no front-end e **Python/Flask** no back-end.
Roda no navegador (site) e também no celular, com o mesmo código.

## O que ele faz

- **Conta por email:** cada pessoa cria a sua conta com email e senha e vê **só as suas** orações,
  resumo e histórico. O app lembra o login (30 dias) e tem o botão **Sair**.
- **Esqueci minha senha:** na tela de entrar, a pessoa recebe por email um **código de 6 dígitos**,
  escolhe uma nova senha e já entra no app. Veja [Recuperação de senha](#recuperação-de-senha).
- **Guias no estilo navegador** no topo, como as abas do Chrome. À direita ficam o seu email
  (com "(admin)" se for administrador) e o botão **Sair** (desligado enquanto há uma oração em andamento).
  - **📢 Avisos** (com um selo mostrando quantos avisos há): os avisos da igreja completos, com
    imagem (toque nela para ver inteira), título, texto, data e a etiqueta **📌 FIXADO**, e o botão
    **↻ Atualizar**. No app, **todos só leem**: quem adiciona e remove avisos é o administrador,
    editando os arquivos da pasta `avisos/` (veja [Avisos da igreja](#avisos-da-igreja)).
  - **🙏 Oração** (com uma bolinha verde quando o cronômetro está rodando), dividida em duas partes:
    - **Pedidos de oração:** um mural com os pedidos de todas as pessoas. Você publica o seu
      (até 500 caracteres), se quiser **como anônimo**, e marca **"🙏 Estou orando"** nos pedidos
      dos outros (o botão vira "🙏 Orando · N", com quantas pessoas estão orando). Filtro
      **Todos | Meus**. Só quem publicou ou um administrador apaga um pedido. O email de quem
      publica nunca aparece: só o nome antes do @, ou "Anônimo".
    - **Tempo de oração:** o cronômetro.
      - **Modo livre:** conta para cima. **Modo com meta:** contagem regressiva de 5, 10, 15 ou
        30 minutos; vibra no celular quando acaba.
      - Pausar, continuar, zerar e **concluir e salvar** a sessão, com uma intenção opcional.
      - **Sua constância:** tempo de hoje, dos últimos 7 dias, total e **sequência de dias seguidos**.
      - **Histórico** das sessões, com exclusão em dois toques.
  - **📊 Meu progresso:** o **seu** tempo de oração por **semana** (domingo a sábado) ou por **mês**,
    com as setas **‹ ›** para ver os períodos anteriores. Mostra o total, a média por dia, os dias
    com oração (ex.: "4 de 7"), o melhor dia, a comparação com o período anterior
    ("▲ 20 min a mais que a semana passada") e um gráfico de barras por dia (toque numa barra para
    ver o tempo daquele dia; o dia de hoje fica destacado). **Cada pessoa vê só o próprio tempo**,
    nem o administrador vê o dos outros. Atualiza sozinho quando você salva ou exclui uma oração.
  - As guias continuam "abertas" por trás: o cronômetro **não para** quando você troca de guia.
    No celular, a faixa de guias rola para o lado.
- **Rodapé com os créditos** no fim de cada página (aparece quando você rola até o final):
  "Tempo de Oração · © ano" e "Criado por Isaac Rodrigues Loureiro · izaccode". O ano muda sozinho.
- **Barra lateral à esquerda** (telas com 960 px ou mais) com:
  - **Avisos da igreja:** lista curta, com miniatura da imagem. Clicando num aviso, abre a guia Avisos já rolada até ele,
    com o aviso destacado por alguns segundos.
  - **Metas de oração** (de cada pessoa): metas de **tempo** (ex.: 15 min por dia, 2 h por semana,
    10 h por mês), com barra de progresso calculada sozinha a partir das orações salvas, e
    **alvos de oração** (ex.: "pela saúde da vó Maria") que a pessoa marca como concluídos.
  - No celular (tela estreita), a barra lateral some e aparece a guia **🎯 Metas** com o mesmo conteúdo.

## Estrutura

```
oracao/
├── api/index.py        entrada da API na Vercel (usa o backend/app.py)
├── vercel.json         configuração da Vercel (site + API no mesmo endereço)
├── requirements.txt    dependências Python da Vercel
├── avisos/             avisos da igreja (editados à mão pelo administrador)
│   ├── avisos.json     lista de avisos
│   ├── imagens/        imagens dos avisos
│   └── LEIA-ME.md      como adicionar e remover um aviso
├── backend/            API Flask + banco (SQLite no PC, Postgres na Vercel)
│   ├── app.py
│   ├── banco.py        mesma API de banco para SQLite e Postgres
│   ├── test_app.py     testes automáticos (pytest)
│   ├── .env.exemplo    modelo de configuração do email (copie para .env)
│   └── requirements.txt
└── frontend/           app Expo (React Native + web)
    ├── App.js          escolhe a tela (entrar ou app) + barra de guias e barra lateral
    └── src/
        ├── api.js            chamadas à API e login guardado no aparelho
        ├── TelaEntrar.js     tela de entrar / criar conta
        ├── TelaRecuperarSenha.js  "Esqueci minha senha" (código por email)
        ├── GuiaAvisos.js     guia Avisos (lista completa, só leitura)
        ├── PedidosOracao.js  mural de pedidos de oração
        ├── TempoOracao.js    cronômetro, constância e histórico
        ├── Dashboard.js      guia Meu progresso (semana/mês, gráfico de barras)
        ├── Rodape.js         créditos no fim de cada página
        ├── PainelLateral.js  barra lateral: avisos (resumo) e metas de oração
        ├── cores.js          cores do app
        └── formato.js        formatação de tempo e data
```

## Como rodar

Você precisa de **Python 3.10+** e **Node.js 20+**. Abra dois terminais.

### 1. Back-end (terminal 1)

```bash
cd backend
python -m venv venv
venv\Scripts\activate          # Windows  (Linux/Mac: source venv/bin/activate)
pip install -r requirements.txt
python app.py
```

> Atualizou o projeto? Rode `pip install -r requirements.txt` de novo (entrou o `psycopg`, usado
> só quando há `DATABASE_URL`).

A API sobe em `http://localhost:5000`. Teste em `http://localhost:5000/api/health`.
O banco `oracao.db` é criado sozinho na primeira execução.

> **Já usava a versão anterior?** Não precisa apagar o banco: as tabelas novas (metas e
> pedidos de oração) são criadas sozinhas, e a conta mais antiga vira administradora.
> Os avisos antigos, criados pelo app, ficam guardados no banco mas não aparecem mais:
> agora os avisos vêm da pasta `avisos/`.

> **Atualizou para a versão com recuperação de senha?** Rode `pip install -r requirements.txt`
> de novo (entrou o `python-dotenv`). Os logins salvos continuam valendo.

> **Já usava a versão sem login?** Rode `pip install -r requirements.txt` e `npm install` de novo.
> O banco antigo é atualizado sozinho, e as sessões que você já tinha salvo vão para a
> **primeira conta criada**. Então crie a sua conta antes de qualquer outra pessoa.

### 2. Front-end (terminal 2)

```bash
cd frontend
npm install
npm run web
```

Abre o site em `http://localhost:8081`.

### No celular

1. Instale o app **Expo Go** (Android/iPhone).
2. Descubra o IP do seu PC na rede Wi-Fi (`ipconfig` no Windows), por exemplo `192.168.0.10`.
3. Crie o arquivo `frontend/.env` com:
   ```
   EXPO_PUBLIC_API_URL=http://192.168.0.10:5000
   ```
4. Rode `npm start` e leia o QR code com o Expo Go. PC e celular precisam estar na mesma rede.
   Se o celular não conectar, libere a porta 5000 no firewall do Windows.

## Avisos da igreja

Os avisos **não são criados pelo app**. O administrador edita os arquivos da pasta `avisos/`,
na raiz do projeto, e todos os usuários só visualizam:

- `avisos/avisos.json`: a lista de avisos. Cada um tem `id` (único, sem espaços) e `titulo`
  (obrigatórios), e pode ter `texto`, `imagem`, `data` (`AAAA-MM-DD`) e `fixado` (`true`/`false`).
- `avisos/imagens/`: as imagens citadas em `"imagem"` (jpg, jpeg, png, webp ou gif).

```json
[
  {
    "id": "culto-domingo",
    "titulo": "Culto de domingo às 19h",
    "texto": "Traga sua família! Teremos Santa Ceia.",
    "imagem": "culto-domingo.jpg",
    "data": "2026-12-14",
    "fixado": true
  }
]
```

O arquivo é lido a cada requisição, então **não precisa reiniciar o servidor**: basta tocar em
**↻ Atualizar** na guia Avisos. Itens sem `id` ou `titulo` são ignorados; se o JSON tiver um erro,
o app mostra a lista vazia e o erro aparece no terminal do Flask. Passo a passo em
[`avisos/LEIA-ME.md`](avisos/LEIA-ME.md). Para usar outra pasta, defina a variável de ambiente
`AVISOS_DIR`.

## Como funciona o login

- A senha **nunca é guardada pura**: o banco guarda só um *hash* dela (`werkzeug.security`).
- Ao entrar ou criar conta, a API devolve um **token** assinado, válido por 30 dias.
  O app guarda esse token no aparelho e manda em toda chamada no cabeçalho
  `Authorization: Bearer <token>`.
- Todas as rotas de sessões e resumo exigem o token e só mexem nas sessões da própria pessoa.
  Uma pessoa não consegue ver nem apagar a sessão de outra.
- **Chave secreta:** o token é assinado com uma chave. Em casa, ela é criada sozinha no arquivo
  `backend/.secret_key` (não vai para o Git). **Ao publicar a API** (Render, Railway…), crie a
  variável de ambiente `SECRET_KEY` com um texto longo e aleatório, por exemplo o resultado de
  `python -c "import secrets; print(secrets.token_hex(32))"`. Se a chave mudar, todo mundo
  precisa entrar de novo.
- **Trocar a senha desconecta os outros aparelhos:** o token guarda a "versão" da senha.
  Depois de uma troca, os logins antigos recebem *"sua senha foi trocada, entre de novo"*.

## Recuperação de senha

1. Na tela de entrar, a pessoa toca em **Esqueci minha senha**, digita o email e toca em **Enviar código**.
2. Se o email tiver conta, chega um **código de 6 dígitos** que vale **15 minutos**. A resposta da API
   é sempre a mesma, com ou sem conta, para ninguém descobrir quais emails estão cadastrados.
3. Ela digita o código, a nova senha e a confirmação e toca em **Trocar senha**: já entra logada.

Proteções: o código é guardado só como *hash*; no máximo **1 código por minuto** por conta (o link
"Reenviar código" fica desligado por 60 s); pedir um código novo invalida o anterior; depois de
**5 tentativas erradas** o código não vale mais; e cada código só pode ser usado uma vez.

### Configurar o envio de email

Copie `backend/.env.exemplo` para `backend/.env` e preencha (o `.env` tem senha e **não vai para o Git**):

```
SMTP_HOST=smtp.gmail.com
SMTP_PORT=587
SMTP_USUARIO=suaigreja@gmail.com
SMTP_SENHA=abcdabcdabcdabcd
EMAIL_REMETENTE=Tempo de Oração <suaigreja@gmail.com>
```

- **Gmail:** ative a verificação em duas etapas e crie uma **senha de app** em
  <https://myaccount.google.com/apppasswords>. Use essa senha de 16 letras em `SMTP_SENHA`
  (a senha normal do Gmail não funciona).
- A conexão usa a porta 587 com STARTTLS. Reinicie o `python app.py` depois de mudar o `.env`.
- **Sem `SMTP_HOST` (modo de desenvolvimento)** nenhum email é enviado: o código aparece no terminal
  do backend, numa linha como
  `=== CÓDIGO DE RECUPERAÇÃO para ana@exemplo.com: 123456 (vale 15 min) ===`.
- Se o envio falhar (senha errada, servidor fora do ar), o erro aparece no terminal e o app
  continua funcionando.

## Publicar na Vercel

Site (Expo web) e API (Flask) ficam num **projeto só**, no mesmo endereço: o site em `/` e a
API em `/api/...`. Na Vercel o SQLite não guarda dados, então lá o banco é **Postgres (Neon)**.
No PC nada muda: sem `DATABASE_URL`, continua usando o `backend/oracao.db`.

1. Suba o projeto para o GitHub e importe o repositório na Vercel (**Add New > Project**).
   Deixe a pasta raiz como está: o `vercel.json` já diz como instalar, montar o site
   (`frontend/dist`) e onde fica a API (`api/index.py`).
2. No projeto da Vercel, abra **Storage > Create Database > Neon (Postgres)** e conecte ao projeto.
   A Vercel cria a variável `DATABASE_URL` sozinha.
3. Em **Settings > Environment Variables**, crie as demais variáveis e faça um novo deploy.

| Variável | Obrigatória? | O que é |
|---|---|---|
| `DATABASE_URL` | sim | Endereço do Postgres. Criada pelo Neon (aceita também `POSTGRES_URL`). As tabelas são criadas sozinhas no primeiro acesso. |
| `SECRET_KEY` | sim | Chave que assina os logins: um texto longo e aleatório, por exemplo o resultado de `python -c "import secrets; print(secrets.token_hex(32))"`. Se mudar, todo mundo precisa entrar de novo. |
| `SMTP_HOST` | para enviar email | Servidor de email (ex.: `smtp.gmail.com`). Sem ele, os códigos de "Esqueci minha senha" **não são enviados** (aparecem só nos logs da Vercel). |
| `SMTP_PORT` | não | Porta do servidor (padrão `587`, com STARTTLS). |
| `SMTP_USUARIO` | para enviar email | Usuário do email (ex.: `suaigreja@gmail.com`). |
| `SMTP_SENHA` | para enviar email | Senha do email (no Gmail, a **senha de app**). |
| `EMAIL_REMETENTE` | não | Quem aparece como remetente (ex.: `Tempo de Oração <suaigreja@gmail.com>`). |

Sem `SECRET_KEY` ou sem `DATABASE_URL`, a API não sobe e o log da Vercel diz qual falta.

- **Avisos:** a pasta `avisos/` vai junto no deploy. Para mudar um aviso na Vercel, edite os
  arquivos, faça commit e push: a Vercel publica de novo sozinha.
- **Endereço da API no site:** publicado, o site chama a API no próprio endereço (`/api/...`).
  No PC (`localhost`) continua chamando `http://localhost:5000`. Para forçar outro endereço,
  defina `EXPO_PUBLIC_API_URL` (no `frontend/.env` ou nas variáveis da Vercel).
- **Dados do PC:** o banco do PC (`oracao.db`) não vai para a Vercel; lá começa vazio, e a
  primeira conta criada vira administradora.

## Rotas da API

| Método | Rota | Login? | O que faz |
|---|---|---|---|
| GET | `/api/health` | não | Verifica se a API está no ar |
| POST | `/api/cadastro` | não | Cria conta: `{"email": "...", "senha": "..."}` (senha com 6+ caracteres) |
| POST | `/api/login` | não | Entra: mesmo corpo; devolve `{"token": "...", "usuario": {...}}` |
| GET | `/api/eu` | sim | Mostra a conta logada |
| POST | `/api/senha/esqueci` | não | Pede o código por email: `{"email": "..."}`; resposta sempre igual |
| POST | `/api/senha/redefinir` | não | Troca a senha: `{"email": "...", "codigo": "123456", "nova_senha": "..."}`; devolve o mesmo que o login |
| GET | `/api/sessoes?limite=30` | sim | Lista as suas sessões mais recentes |
| POST | `/api/sessoes` | sim | Salva uma sessão |
| DELETE | `/api/sessoes/<id>` | sim | Exclui uma sessão sua |
| GET | `/api/resumo?tz=-180` | sim | Hoje, 7 dias, total e sequência (tz = fuso em minutos) |
| GET | `/api/dashboard?periodo=semana&deslocamento=0&tz=-180` | sim | Seu tempo por dia na semana (domingo a sábado) ou no mês (`periodo=mes`). `deslocamento` 0 = período atual, 1 = anterior… (até 52) |
| GET | `/api/avisos` | sim | Lista os avisos de `avisos/avisos.json` (fixados primeiro, depois a data mais nova) |
| GET | `/api/avisos/imagens/<arquivo>` | não | Imagem de um aviso (jpg, jpeg, png, webp ou gif) |
| GET | `/api/metas?tz=-180` | sim | Lista suas metas com o progresso |
| POST | `/api/metas` | sim | Meta de tempo `{"titulo": "...", "minutos": 15, "periodo": "dia"}` (dia, semana ou mes) ou alvo `{"titulo": "..."}` |
| PUT | `/api/metas/<id>` | sim | Edita meta ou marca alvo: `{"concluida": true}` |
| DELETE | `/api/metas/<id>` | sim | Apaga uma meta sua |
| GET | `/api/pedidos` | sim | Mural com os pedidos de todas as pessoas (mais novos primeiro, até 200) |
| POST | `/api/pedidos` | sim | Publica pedido: `{"texto": "...", "anonimo": false}` (texto até 500 caracteres) |
| POST | `/api/pedidos/<id>/orar` | sim | Liga/desliga o seu "Estou orando" e devolve o pedido atualizado |
| DELETE | `/api/pedidos/<id>` | sim | Apaga o pedido (só quem publicou ou um admin) |

Exemplo de resposta do `/api/dashboard` (um item em `dias` para cada dia do período, inclusive os
dias sem oração; a média divide o total pelos dias que já passaram):

```json
{
  "periodo": "semana",
  "deslocamento": 0,
  "inicio": "2026-12-06",
  "fim": "2026-12-12",
  "hoje": "2026-12-09",
  "titulo": "6 a 12 de dez. de 2026",
  "dias": [{"data": "2026-12-06", "rotulo": "Dom", "segundos": 600, "sessoes": 1}],
  "total_segundos": 600,
  "total_sessoes": 1,
  "dias_com_oracao": 1,
  "media_por_dia_segundos": 150,
  "melhor_dia": {"data": "2026-12-06", "segundos": 600},
  "periodo_anterior_segundos": 1200
}
```

No mês, o `rotulo` é o número do dia ("1", "2"…) e o título é como "dezembro de 2026".

Cada pedido vem assim (o email de quem publicou nunca é enviado):

```json
{
  "id": 7,
  "texto": "Pela cirurgia da minha mãe na sexta",
  "anonimo": false,
  "autor": "ana.silva",
  "meu": false,
  "pode_apagar": false,
  "orando": 3,
  "eu_orando": true,
  "criado_em": "2026-12-08T18:20:00+00:00"
}
```

Exemplo de corpo do POST de `/api/sessoes`:

```json
{
  "duracao_segundos": 600,
  "modo": "meta",
  "meta_segundos": 600,
  "intencao": "Gratidão",
  "inicio": "2026-12-07T19:30:00Z"
}
```

## Testes

```bash
cd backend
pytest
```

Os testes cobrem também avisos (lidos do JSON, ordem, itens inválidos ignorados, JSON quebrado,
imagens servidas sem sair da pasta), metas (progresso por dia,
semana e mês; cada pessoa só vê as suas), pedidos de oração (anônimo não revela o email,
"Estou orando" liga e desliga, outra pessoa não apaga, admin apaga) e o login: cadastro, senha errada, email repetido, rotas sem token
e a garantia de que cada pessoa só vê e apaga as próprias sessões. O dashboard é testado com dias sem
oração, mês, períodos anteriores, comparação, fuso (23h30 em Teresina conta no dia certo) e
isolamento entre pessoas. A recuperação de senha é testada
sem enviar email de verdade (fluxo completo, token antigo recusado, email inexistente, código errado,
expirado, usado duas vezes, 5 tentativas e limite de 1 código por minuto).

## Ideias para evoluir

- Tela para o administrador **dar permissão de admin** a outras pessoas (hoje só a primeira conta é admin;
  dá para mudar direto no banco com `UPDATE usuarios SET admin = 1 WHERE email = '...'`).
- Avisos que somem sozinhos depois da data.
- Ligar uma sessão de oração a um alvo específico.

- **Confirmar o email** no cadastro, com um link enviado para a pessoa.
- Limitar tentativas de login seguidas, para dificultar quem tenta adivinhar senhas.
- Entrar com Google.
- Lembrete diário com notificação (`expo-notifications`).
- Manter a tela acesa durante a oração (`expo-keep-awake`).

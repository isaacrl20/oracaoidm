# Avisos da igreja

Os avisos que aparecem no app vêm desta pasta. No app, todos só leem; para mudar,
edite os arquivos aqui. Não precisa reiniciar o servidor: o app lê o arquivo de novo
cada vez que alguém abre ou atualiza a guia **Avisos** (botão **↻ Atualizar**).

## Adicionar um aviso

1. (Opcional) Coloque a imagem na pasta `imagens/`, por exemplo `imagens/retiro.jpg`.
   Formatos aceitos: `.jpg`, `.jpeg`, `.png`, `.webp` e `.gif`.
   Imagens deitadas (16:9) ficam melhores no cartão.
2. Abra `avisos.json` e acrescente um item na lista (separe os itens com vírgula):

```json
{
  "id": "retiro-jovens",
  "titulo": "Retiro de jovens",
  "texto": "De 9 a 11 de janeiro. Inscrições com a secretaria.",
  "imagem": "retiro.jpg",
  "data": "2027-01-09",
  "fixado": false
}
```

| Campo | Obrigatório? | O que é |
|---|---|---|
| `id` | sim | Nome único do aviso, sem espaços (ex.: `retiro-jovens`) |
| `titulo` | sim | Título do aviso |
| `texto` | não | Detalhes |
| `imagem` | não | Nome do arquivo dentro de `imagens/` |
| `data` | não | Data no formato `AAAA-MM-DD` (ex.: `2026-12-14`) |
| `fixado` | não | `true` para aparecer no topo, com a etiqueta 📌 FIXADO |

Ordem no app: os fixados primeiro e depois os de data mais nova.

## Remover um aviso

Apague o item do `avisos.json` (e, se quiser, a imagem dele em `imagens/`).

## Se o aviso não aparecer

- Um aviso sem `id` ou sem `titulo`, ou com `id` repetido ou com espaço, é ignorado.
- Se o JSON tiver um erro (ex.: vírgula sobrando no último item), o app mostra
  **nenhum aviso** e o erro aparece no terminal onde o `python app.py` está rodando.
  Abrindo o arquivo no VS Code, o erro fica sublinhado em vermelho.
- Se a imagem não existir em `imagens/`, o aviso aparece sem imagem.

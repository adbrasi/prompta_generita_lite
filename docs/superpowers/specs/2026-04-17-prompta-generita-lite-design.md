# prompta_generita_lite — Design

Data: 2026-04-17

## Objetivo

Fork simplificado do `prompta_generita` para o ComfyUI. Remove toda a lógica de
seleção de personagem (planilha `.xlsx`, Civitai API, LLM via OpenRouter/Groq) e
mantém um único fluxo manual: o usuário descreve o personagem e os outfits de
cada seção em texto livre.

## Escopo

Incluso:

- Input de texto livre `character_description`
- Inputs `s1_outfit` / `s2_outfit` / `s3_outfit` (separadores `/cut`, distribuição automática)
- Sources de seção em arquivos `.txt` (`sections/`)
- `pingpong` para alternar com par `V2`
- Backgrounds distribuídos
- Seed reprodutível

Excluso (removido do original):

- Planilha `.xlsx`, pandas, `CharacterSheetCache`
- Filtro por `TAGS RULE`, faixa sequencial, pool top-N
- Civitai API (`CivitaiAPI`, `parse_civitai_input`, `get_civitai_details`)
- Integração LLM (OpenRouter/Groq): `_call_llm`, `_extract_json`,
  `extrair_info_civitai`, `escolher_outfits_inteligente`
- `s1/s2/s3_outfit_count` (quantidade agora vem do que o usuário escreve)
- Outputs `civitai_id`, `tags_rule`, `pixiv_tag`

## Inputs do node

```
character_description  : STRING multiline
s1_outfit              : STRING multiline    # "outfit A /cut outfit B"
s2_outfit              : STRING multiline
s3_outfit              : STRING multiline
s1_source              : ENUM(sections/*.txt)
s2_source              : ENUM(sections/*.txt)
s3_source              : ENUM(sections/*.txt)
s1_prompt_count        : INT (0-100, default 1)
s2_prompt_count        : INT (0-100, default 1)
s3_prompt_count        : INT (0-100, default 1)
background             : STRING multiline   # "bg1 /cut bg2" ou "bg1 / bg2"
pingpong               : BOOLEAN (default False)
seed                   : INT (-1 = time-based)
```

## Outputs

```
RETURN_TYPES = ("STRING",)
RETURN_NAMES = ("generated_prompts",)
OUTPUT_IS_LIST = (True,)
```

## Fluxo

Para cada seção `s ∈ {s1, s2, s3}`:

1. Ler `N = sN_prompt_count` linhas do `sN_source` (pingpong alterna com par `V2` se existir).
2. `OutfitParser.parse_outfits(sN_outfit)` → lista de outfits (vazio → `[""]`).
3. `OutfitParser.distribute_outfits(outfits, N)` → lista de N outfits com shuffle.
4. Para cada par `(prompt_line, outfit)`, combinar `character_description + outfit + prompt_line`
   e limpar com `PromptCleaner.cleanup_tags`.

Se `background` preenchido, distribuir entre todos os prompts finais
(`_parse_backgrounds` + `_distribute_backgrounds`).

## Reaproveitamento do código original

Mantém:

- `PromptFileCache`, `OutfitDistribution`, `OutfitParser`, `PromptCleaner`,
  `EnhancedRandomGenerator`
- Lógica de `_select_section_prompts` (com pingpong)
- `_parse_backgrounds` / `_distribute_backgrounds`
- `_build_prompt`

## Estrutura de arquivos

```
prompta_generita_lite/
├── __init__.py
├── prompt_generator_node.py
├── sections/
│   ├── section1.txt
│   ├── section1V2.txt
│   ├── section2.txt
│   ├── section2V2.txt
│   ├── section3.txt
│   ├── section3V2.txt
│   └── futaSection.txt
├── README.md
└── .gitignore
```

Sem dependências externas: só `random`, `re`, `time`, `logging`, `pathlib`,
`typing`, `dataclasses`. `pandas` e `urllib` saem.

## Validação

- `python -c "from prompt_generator_node import PackPromptGeneratorNode; PackPromptGeneratorNode.INPUT_TYPES()"`
- Execução manual com `gerar(...)` validando que listas de prompts saem
  no formato esperado.

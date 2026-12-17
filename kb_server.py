"""MCP layer for the knowledge base: names, descriptions and parameters only.

All reading, validation and search logic lives in kb.py.
"""

from fastmcp import FastMCP
from pydantic import Field

import kb

# Clients may load tools on demand and show only their names up front;
# the server instructions stay visible, so they carry the "when to use" signal.
mcp = FastMCP(
    "KnowledgeBaseMCP",
    instructions="""The user's personal study notes (in Portuguese): topics they already studied, such as Terraform, AWS, Kubernetes, RAG, agents and MCP.
Use these tools whenever the user asks to recall, review or look up something they studied or noted ("o que eu estudei", "onde anotei", "me lembra"),
instead of answering from general knowledge or reading files directly.
When the user works in a project whose technology matches a topic (e.g. *.tf files -> terraform) and asks for a review, audit or setup,
call get_apply for that topic and check the project against the checklist.""",
)


@mcp.tool(
    name="list_topics",
    description="""List every topic in the user's personal study knowledge base (content in Portuguese).
Call this first to discover valid topic names before calling get_summary or other tools that take a topic.
Returns one entry per topic:
- topic: identifier to pass to other tools (lowercase slug, e.g. "terraform", "aws-bedrock-agents")
- summary: one-line description of what the topic covers
- sections: number of detailed sections available
- updated_at: last update date (YYYY-MM-DD)""",
    annotations={"readOnlyHint": True},
)
def list_topics() -> list[dict]:
    return kb.list_topics()


@mcp.tool(
    name="get_summary",
    description="""Read the concise summary of one topic from the user's study knowledge base (content in Portuguese).
Use when the user wants to recall, review or apply what they already studied about a subject.
If you don't know the exact topic name, call list_topics first.
Returns markdown with a one-line definition, the key points worth remembering,
and the numbered list of detailed sections available for that topic.
Use get_section to read any of those sections in full.""",
    annotations={"readOnlyHint": True},
)
def get_summary(
    topic: str = Field(
        description='Topic identifier exactly as returned by list_topics (lowercase slug, e.g. "terraform")'
    ),
) -> str:
    return kb.read_summary(topic)


@mcp.tool(
    name="get_section",
    description="""Read one detailed section of a topic from the user's study knowledge base (content in Portuguese).
Use when the summary is not enough: the user wants depth, examples or pitfalls on one specific aspect of a subject.
Call get_summary first to see the numbered list of sections for the topic.
Returns the section as markdown: the explanation, why it matters, short examples and common pitfalls.""",
    annotations={"readOnlyHint": True},
)
def get_section(
    topic: str = Field(
        description='Topic identifier exactly as returned by list_topics (lowercase slug, e.g. "terraform")'
    ),
    section_number: int = Field(
        description="Section number as shown in get_summary's section list (e.g. 7 for '07 Lendo o plan a fundo')"
    ),
) -> str:
    return kb.read_section(topic, section_number)


@mcp.tool(
    name="get_apply",
    description="""Read the checklist for applying one topic from the user's study knowledge base to a real project (content in Portuguese).
Use when the user is working in a codebase or infrastructure and asks to review, audit, set up or fix something related to a topic,
even if they don't mention the knowledge base (e.g. "review my Terraform setup" -> get_apply("terraform")).
Check the project against it and report which items pass, fail or don't apply.
If you don't know the exact topic name, call list_topics first.
Returns markdown with: signs that the topic applies to a project, a checklist of verifiable items with the reason for each,
and common pitfalls with how to detect them.""",
    annotations={"readOnlyHint": True},
)
def get_apply(
    topic: str = Field(
        description='Topic identifier exactly as returned by list_topics (lowercase slug, e.g. "terraform")'
    ),
) -> str:
    return kb.read_apply(topic)


@mcp.tool(
    name="search_notes",
    description=f"""Search the user's study knowledge base for lines containing any of the given terms (content in Portuguese).
Use when the user asks about a concept and you don't know which topic covers it; if the topic is obvious, prefer get_summary.
Matching ignores case and accents and also matches parts of words ("recri" finds "recriar" and "recriação").
Write terms in Portuguese. If nothing useful comes back, retry with synonyms, the English term or a shorter word stem.
Returns {{"total_matches": int, "results": [...]}} with at most {kb.MAX_RESULTS} results. If total_matches is larger, refine the query.
Each result has:
- topic: topic identifier
- file: file within the topic ("summary.md", "apply.md" or "sections/NN-slug.md")
- section: section number to pass to get_section, or null for summary.md and apply.md
- snippet: the matching line (up to 200 characters)""",
    annotations={"readOnlyHint": True},
)
def search_notes(
    query: str = Field(
        description='One or more space-separated terms; a line matches if it contains any of them (e.g. "replace recriar")'
    ),
) -> dict:
    return kb.search(query)


@mcp.resource(
    uri="kb://index",
    name="kb_index",
    title="Índice da base",
    description="Tabela de assuntos: resumo de uma linha, número de seções e data de atualização",
    mime_type="text/markdown",
)
def index_resource() -> str:
    return kb.read_index()


@mcp.resource(
    "kb://{topic}/summary",
    name="topic_summary",
    title="Resumo do assunto",
    description="O essencial do assunto em poucos bullets e a lista numerada das seções detalhadas",
    mime_type="text/markdown",
)
def summary_resource(topic: str) -> str:
    return kb.read_summary(topic)


@mcp.resource(
    "kb://{topic}/apply",
    name="topic_apply",
    title="Aplicar o assunto num projeto",
    description="Checklist para aplicar o assunto num projeto: como reconhecer que se aplica, itens a verificar e onde costuma dar errado",
    mime_type="text/markdown",
)
def apply_resource(topic: str) -> str:
    return kb.read_apply(topic)


@mcp.resource(
    "kb://{topic}/sections/{section_number}",
    name="topic_section",
    title="Seção detalhada do assunto",
    description="Explicação detalhada de um aspecto do assunto, com exemplos e armadilhas comuns",
    mime_type="text/markdown",
)
def section_resource(topic: str, section_number: int) -> str:
    return kb.read_section(topic, section_number)


MULTIPLE_CHOICE_RULES = """Formato: múltipla escolha, com 4 alternativas (A a D) e só uma correta.
- As alternativas erradas devem ser plausíveis, no padrão de banca FGV: misture um detalhe correto
  numa alternativa errada, ou um detalhe errado numa alternativa que parece certa.
- Varie a posição da alternativa correta entre as perguntas.
- Ao corrigir: diga se acertei, qual era a correta e por que cada alternativa errada está errada."""

ESSAY_RULES = """Formato: discursiva. Eu escrevo a resposta com as minhas palavras.
- Faça perguntas que peçam para explicar, comparar ou decidir num cenário, não para definir termos.
- Ao corrigir: diga o que está correto, o que está errado ou impreciso e o que faltou,
  e mostre como seria uma resposta completa em poucas linhas."""


@mcp.prompt(
    name="quiz_me",
    title="Quiz de revisão",
    description="Quiz interativo sobre um assunto da base, uma pergunta por vez, com correção e indicação das seções a revisar",
)
def quiz_me(
    topic: str = Field(description='Assunto da base, como em list_topics (ex.: "terraform")'),
    num_questions: int = Field(default=5, ge=1, le=15, description="Quantidade de perguntas (1 a 15)"),
    is_essay: bool = Field(default=False, description="true para perguntas discursivas; false para múltipla escolha"),
) -> str:
    summary = kb.read_summary(topic)
    mode_rules = ESSAY_RULES if is_essay else MULTIPLE_CHOICE_RULES

    return f"""Quero revisar o que estudei sobre "{topic}". Abaixo está o resumo das minhas anotações.

<resumo>
{summary}
</resumo>

Conduza um quiz de {num_questions} perguntas sobre esse material.

Como conduzir:
1. Faça uma única pergunta, numerada ("Pergunta 1 de {num_questions}"), e pare. Não mostre a resposta.
2. Espere a minha resposta antes de continuar.
3. Corrija a minha resposta e então faça a próxima pergunta, na mesma mensagem.
4. Depois da última correção, mostre o placar, os pontos em que errei
   e quais seções revisar, pelo número que aparece em "Seções disponíveis" no resumo.

{mode_rules}

Sobre as perguntas:
- Cubra pontos diferentes do resumo; não repita o mesmo conceito.
- Prefira aplicação a decoreba: um cenário concreto ("nesta situação, o que acontece e por quê?") em vez de "o que é X?".
- A resposta correta precisa se apoiar no material acima. Se tiver acesso ao tool get_section,
  pode usá-lo para aprofundar uma pergunta, mas não cobre nada que não esteja nas minhas anotações.
- Comece agora pela pergunta 1."""


if __name__ == "__main__":
    mcp.run(transport="stdio")

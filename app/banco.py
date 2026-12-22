"""Banco de dados (SQLite).

Guarda três coisas:
- lojas: quem usa o sistema (identificada pelo número de WhatsApp)
- conversas: em que ponto está a conversa de cada loja (esperando foto, esperando aprovação...)
- historico: cada legenda gerada e o que a loja fez com ela. É daqui que o sistema "aprende".
"""

import json
import os
import sqlite3
from dataclasses import dataclass, field


@dataclass
class Loja:
    telefone: str
    nome: str = ""
    ramo: str = ""  # ex.: "loja de roupas", "manicure", "assistência de celular"
    cidade: str = ""
    observacoes: str = ""  # preferências que a própria loja escreveu
    logo_caminho: str = ""  # PNG da logo, usado na arte do story
    cor_marca: str = ""     # ex.: "#E91E63"; tirada da logo ou escolhida com o comando "cor"
    modelo_story: str = "simples"  # simples, limpo ou completo (ver app/imagem.py)
    ajustes_story: dict = field(default_factory=dict)  # "botões" da arte que a loja mudou (app/arte.py)


@dataclass
class EstadoConversa:
    etapa: str = "aguardando_foto"  # ou "aguardando_aprovacao"
    imagem_caminho: str | None = None
    imagem_tipo: str | None = None  # ex.: "image/jpeg"
    texto_do_lojista: str = ""  # o que veio escrito junto com a foto
    legenda_atual: dict | None = None
    ajustes_pedidos: list[str] = field(default_factory=list)
    link_feed: str = ""  # preenchido se o feed já foi postado e falta só o story
    esperando_logo: bool = False  # a loja mandou "logo" e a próxima imagem é a logo
    editando_arte: bool = False  # depois da prévia do story, texto livre ajusta a arte
    esperando_exemplo: bool = False  # a loja mandou "exemplo" e a próxima imagem é uma arte modelo
    mais_imagens: list[str] = field(default_factory=list)  # outras fotos do carrossel (a 1ª é imagem_caminho)


class Banco:
    def __init__(self, caminho: str):
        if caminho != ":memory:":
            os.makedirs(os.path.dirname(caminho) or ".", exist_ok=True)
        # check_same_thread=False: o WhatsApp entrega mensagens em outras threads.
        self.con = sqlite3.connect(caminho, check_same_thread=False)
        self.con.row_factory = sqlite3.Row
        self._criar_tabelas()

    def _criar_tabelas(self):
        self.con.executescript(
            """
            CREATE TABLE IF NOT EXISTS lojas (
                telefone TEXT PRIMARY KEY,
                nome TEXT, ramo TEXT, cidade TEXT, observacoes TEXT
            );
            CREATE TABLE IF NOT EXISTS conversas (
                telefone TEXT PRIMARY KEY,
                estado_json TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS historico (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                telefone TEXT NOT NULL,
                criado_em TEXT DEFAULT CURRENT_TIMESTAMP,
                produto TEXT,
                legenda TEXT,
                hashtags TEXT,
                acao TEXT NOT NULL,   -- 'aprovada', 'ajuste', 'rejeitada', 'importada'
                comentario TEXT       -- o pedido de ajuste, quando houver
            );
            """
        )
        # Bancos criados antes da logo não têm estas colunas: acrescenta sem apagar nada.
        colunas = {linha[1] for linha in self.con.execute("PRAGMA table_info(lojas)")}
        for coluna, padrao in (("logo_caminho", ""), ("cor_marca", ""), ("modelo_story", "simples"),
                               ("ajustes_story", "{}")):
            if coluna not in colunas:
                self.con.execute(f"ALTER TABLE lojas ADD COLUMN {coluna} TEXT DEFAULT '{padrao}'")
        self.con.commit()

    # ---------- lojas ----------
    def buscar_loja(self, telefone: str) -> Loja | None:
        linha = self.con.execute("SELECT * FROM lojas WHERE telefone = ?", (telefone,)).fetchone()
        if not linha:
            return None
        dados = {k: v for k, v in dict(linha).items() if v is not None}
        dados["ajustes_story"] = json.loads(dados.get("ajustes_story") or "{}")
        return Loja(**dados)

    def salvar_loja(self, loja: Loja):
        self.con.execute(
            "INSERT OR REPLACE INTO lojas (telefone, nome, ramo, cidade, observacoes,"
            " logo_caminho, cor_marca, modelo_story, ajustes_story) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (loja.telefone, loja.nome, loja.ramo, loja.cidade, loja.observacoes,
             loja.logo_caminho, loja.cor_marca, loja.modelo_story,
             json.dumps(loja.ajustes_story, ensure_ascii=False)),
        )
        self.con.commit()

    # ---------- estado da conversa ----------
    def buscar_estado(self, telefone: str) -> EstadoConversa:
        linha = self.con.execute(
            "SELECT estado_json FROM conversas WHERE telefone = ?", (telefone,)
        ).fetchone()
        return EstadoConversa(**json.loads(linha[0])) if linha else EstadoConversa()

    def salvar_estado(self, telefone: str, estado: EstadoConversa):
        self.con.execute(
            "INSERT OR REPLACE INTO conversas VALUES (?, ?)",
            (telefone, json.dumps(estado.__dict__, ensure_ascii=False)),
        )
        self.con.commit()

    # ---------- histórico (aprendizado) ----------
    def registrar(self, telefone: str, legenda: dict, acao: str, comentario: str = ""):
        self.con.execute(
            "INSERT INTO historico (telefone, produto, legenda, hashtags, acao, comentario)"
            " VALUES (?, ?, ?, ?, ?, ?)",
            (
                telefone,
                legenda.get("produto", ""),
                legenda.get("legenda", ""),
                " ".join(legenda.get("hashtags", [])),
                acao,
                comentario,
            ),
        )
        self.con.commit()

    def legendas_aprovadas(self, telefone: str, limite: int = 5) -> list[sqlite3.Row]:
        return self.con.execute(
            "SELECT produto, legenda, hashtags FROM historico"
            " WHERE telefone = ? AND acao = 'aprovada' ORDER BY id DESC LIMIT ?",
            (telefone, limite),
        ).fetchall()

    def importar_legendas(self, telefone: str, legendas: list[str]) -> int:
        """Guarda as legendas antigas do Instagram da loja (substitui uma importação anterior)."""
        self.con.execute("DELETE FROM historico WHERE telefone = ? AND acao = 'importada'", (telefone,))
        for legenda in legendas:
            self.con.execute(
                "INSERT INTO historico (telefone, legenda, acao) VALUES (?, ?, 'importada')",
                (telefone, legenda),
            )
        self.con.commit()
        return len(legendas)

    def legendas_importadas(self, telefone: str, limite: int = 6) -> list[str]:
        linhas = self.con.execute(
            "SELECT legenda FROM historico WHERE telefone = ? AND acao = 'importada'"
            " ORDER BY id LIMIT ?",
            (telefone, limite),
        ).fetchall()
        return [l[0] for l in linhas]

    def ajustes_recentes(self, telefone: str, limite: int = 15) -> list[str]:
        linhas = self.con.execute(
            "SELECT comentario FROM historico"
            " WHERE telefone = ? AND acao = 'ajuste' AND comentario != ''"
            " ORDER BY id DESC LIMIT ?",
            (telefone, limite),
        ).fetchall()
        return [l[0] for l in linhas]

    def total_rejeitadas(self, telefone: str) -> int:
        return self.con.execute(
            "SELECT COUNT(*) FROM historico WHERE telefone = ? AND acao = 'rejeitada'",
            (telefone,),
        ).fetchone()[0]

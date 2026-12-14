"""Servidor do LicitaBusca. Rode com: python3 app.py"""

from __future__ import annotations

import json
import os
import threading
import time
import uuid
from datetime import datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

from busca import executar
from inteligencia import perfis_publicos
from pncp import MODALIDADES, ErroPncp

RAIZ = Path(__file__).resolve().parent
STATIC = RAIZ / "static"
PORTA = 8765
CACHE: dict[str, tuple[float, dict]] = {}
CACHE_SEGUNDOS = 1800
TRABALHOS: dict[str, dict] = {}
EM_ANDAMENTO: dict[str, str] = {}
TRAVA = threading.Lock()

UFS = {
    "AC", "AL", "AM", "AP", "BA", "CE", "DF", "ES", "GO", "MA", "MG", "MS",
    "MT", "PA", "PB", "PE", "PI", "PR", "RJ", "RN", "RO", "RR", "RS", "SC",
    "SE", "SP", "TO",
}


def _data(valor: str, nome: str) -> datetime:
    try:
        return datetime.strptime(valor, "%Y-%m-%d")
    except (TypeError, ValueError) as erro:
        raise ValueError(f"Informe {nome} no formato ano-mês-dia.") from erro


def _opcional_numero(valor, nome: str) -> float | None:
    if valor is None or valor == "":
        return None
    try:
        numero = float(valor)
    except (TypeError, ValueError) as erro:
        raise ValueError(f"{nome} precisa ser um número.") from erro
    if numero < 0:
        raise ValueError(f"{nome} não pode ser negativo.")
    return numero


def interpretar(corpo: dict) -> dict:
    inicio = _data(str(corpo.get("dataInicial") or ""), "a data inicial")
    fim = _data(str(corpo.get("dataFinal") or ""), "a data final")
    if fim < inicio:
        raise ValueError("A data final precisa ser igual ou posterior à inicial.")

    perfil = str(corpo.get("perfil") or "").strip()
    texto = str(corpo.get("texto") or "").strip()
    if len(texto) > 240:
        raise ValueError("O detalhe da busca passou de 240 caracteres.")

    uf = str(corpo.get("uf") or "").strip().upper()
    if uf and uf not in UFS:
        raise ValueError("UF inválida.")

    valor_min = _opcional_numero(corpo.get("valorMin"), "O valor mínimo")
    valor_max = _opcional_numero(corpo.get("valorMax"), "O valor máximo")
    if valor_min is not None and valor_max is not None and valor_max < valor_min:
        raise ValueError("O valor máximo precisa ser maior que o mínimo.")

    competicao = str(corpo.get("competicaoMax") or "alta")
    dificuldade = str(corpo.get("dificuldadeMax") or "dificil")
    if competicao not in {"baixa", "media", "alta"}:
        raise ValueError("Filtro de competição inválido.")
    if dificuldade not in {"facil", "media", "dificil"}:
        raise ValueError("Filtro de dificuldade inválido.")

    modalidades = corpo.get("modalidades") or [6, 4]
    if not isinstance(modalidades, list) or not modalidades:
        raise ValueError("Escolha ao menos uma modalidade.")
    limpas = []
    for item in modalidades:
        try:
            codigo = int(item)
        except (TypeError, ValueError) as erro:
            raise ValueError("Modalidade inválida.") from erro
        if codigo not in MODALIDADES:
            raise ValueError("Modalidade inválida.")
        if codigo not in limpas:
            limpas.append(codigo)

    return {
        "perfil": perfil,
        "texto": texto,
        "inicio": inicio,
        "fim": fim,
        "uf": uf,
        "valor_min": valor_min,
        "valor_max": valor_max,
        "competicao_max": competicao,
        "dificuldade_max": dificuldade,
        "somente_abertas": bool(corpo.get("somenteAbertas", True)),
        "modalidades": limpas,
    }


def _milhar(numero: int) -> str:
    return f"{numero:,}".replace(",", ".")


def _andamento(lidas: int, total: int, detalhe: str) -> str:
    texto = f"Lendo todas as publicações: {_milhar(lidas)}"
    if total:
        texto += f" de cerca de {_milhar(total)}"
    return f"{texto}. {detalhe}."


def _rodar(identificador: str, pedido: dict, chave: str) -> None:
    def progresso(lidas: int, total: int, detalhe: str, parcial: dict | None = None) -> None:
        with TRAVA:
            job = TRABALHOS.get(identificador)
            if not job or job["pronto"]:
                return
            achados = int((parcial or {}).get("compativeis") or 0)
            if achados == 0:
                cabeca = "Nenhum compatível até agora."
            elif achados == 1:
                cabeca = "1 compatível já na tela."
            else:
                cabeca = f"{_milhar(achados)} compatíveis já na tela."
            job["mensagem"] = f"{cabeca} {_andamento(lidas, total, detalhe)}"
            job["lidas"] = lidas
            job["total"] = total
            if parcial is not None:
                job["parcial"] = parcial

    try:
        inicio = time.time()
        resultado = executar(pedido, progresso)
        resultado["segundos"] = round(time.time() - inicio, 1)
        with TRAVA:
            CACHE[chave] = (time.time(), resultado)
            job = TRABALHOS[identificador]
            job["pronto"] = True
            job["resultado"] = resultado
            job["mensagem"] = "Leitura concluída."
    except Exception as erro:
        texto = str(erro) if isinstance(erro, (ValueError, ErroPncp)) else (
            "A busca falhou antes de terminar. Tente de novo em instantes."
        )
        with TRAVA:
            job = TRABALHOS[identificador]
            job["pronto"] = True
            job["erro"] = texto
            job["mensagem"] = texto
    finally:
        with TRAVA:
            if EM_ANDAMENTO.get(chave) == identificador:
                del EM_ANDAMENTO[chave]


def _chave_cache(pedido: dict) -> str:
    copia = dict(pedido)
    copia["inicio"] = pedido["inicio"].strftime("%Y-%m-%d")
    copia["fim"] = pedido["fim"].strftime("%Y-%m-%d")
    return json.dumps(copia, sort_keys=True, ensure_ascii=False)


class Aplicacao(BaseHTTPRequestHandler):
    def log_message(self, formato: str, *args) -> None:
        print(f"[licitabusca] {self.address_string()} {formato % args}")

    def _enviar(self, status: int, conteudo: bytes, tipo: str) -> None:
        self.send_response(status)
        self.send_header("Content-Type", tipo)
        self.send_header("Content-Length", str(len(conteudo)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(conteudo)

    def _json(self, status: int, payload: dict) -> None:
        corpo = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self._enviar(status, corpo, "application/json; charset=utf-8")

    def _arquivo(self, relativo: str) -> None:
        destino = (STATIC / relativo).resolve()
        if not str(destino).startswith(str(STATIC.resolve())) or not destino.is_file():
            self._json(404, {"erro": "Não encontrei essa página."})
            return
        tipos = {
            ".html": "text/html; charset=utf-8",
            ".css": "text/css; charset=utf-8",
            ".js": "text/javascript; charset=utf-8",
            ".svg": "image/svg+xml",
        }
        self._enviar(200, destino.read_bytes(), tipos.get(destino.suffix, "application/octet-stream"))

    def do_GET(self) -> None:  # noqa: N802
        caminho = unquote(urlparse(self.path).path)
        if caminho in ("/", "/index.html"):
            self._arquivo("index.html")
            return
        if caminho == "/api/andamento":
            consulta = parse_qs(urlparse(self.path).query)
            identificador = (consulta.get("id") or [""])[0]
            with TRAVA:
                job = TRABALHOS.get(identificador)
                if not job:
                    self._json(404, {"erro": "Essa busca não está mais em andamento. Comece de novo."})
                    return
                payload = {
                    "pronto": job["pronto"],
                    "id": identificador,
                    "mensagem": job["mensagem"],
                    "lidas": job["lidas"],
                    "total": job["total"],
                    "parcial": job.get("parcial"),
                }
                if job["pronto"] and job["erro"]:
                    payload["erro"] = job["erro"]
                elif job["pronto"]:
                    payload["resultado"] = job["resultado"]
            self._json(200, payload)
            return
        if caminho == "/api/perfis":
            self._json(200, {"perfis": perfis_publicos(), "modalidades": [
                {"id": codigo, "nome": nome} for codigo, nome in MODALIDADES.items()
            ]})
            return
        if caminho.startswith("/static/"):
            self._arquivo(caminho.removeprefix("/static/"))
            return
        self._json(404, {"erro": "Não encontrei essa página."})

    def do_POST(self) -> None:  # noqa: N802
        caminho = urlparse(self.path).path
        if caminho != "/api/buscar":
            self._json(404, {"erro": "Não encontrei essa consulta."})
            return
        try:
            tamanho = int(self.headers.get("Content-Length") or "0")
        except ValueError:
            tamanho = 0
        if tamanho <= 0 or tamanho > 20_000:
            self._json(400, {"erro": "A consulta chegou vazia ou grande demais."})
            return
        try:
            bruto = json.loads(self.rfile.read(tamanho).decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            self._json(400, {"erro": "Não consegui ler a consulta."})
            return
        try:
            pedido = interpretar(bruto)
            chave = _chave_cache(pedido)
            agora = time.time()
            with TRAVA:
                guardado = CACHE.get(chave)
                if guardado and agora - guardado[0] < CACHE_SEGUNDOS:
                    self._json(200, {"pronto": True, "resultado": guardado[1]})
                    return
                existente = EM_ANDAMENTO.get(chave)
                if existente and not TRABALHOS.get(existente, {}).get("pronto"):
                    self._json(200, {"pronto": False, "id": existente})
                    return
                identificador = uuid.uuid4().hex
                TRABALHOS[identificador] = {
                    "pronto": False,
                    "mensagem": "Começando a ler todas as publicações do período.",
                    "lidas": 0,
                    "total": 0,
                    "resultado": None,
                    "parcial": None,
                    "erro": "",
                    "quando": agora,
                }
                EM_ANDAMENTO[chave] = identificador
            threading.Thread(
                target=_rodar,
                args=(identificador, pedido, chave),
                daemon=True,
            ).start()
            self._json(200, {"pronto": False, "id": identificador})
        except ValueError as erro:
            self._json(400, {"erro": str(erro)})
        except ErroPncp as erro:
            self._json(502, {"erro": str(erro)})
        except Exception:
            self._json(500, {"erro": "A busca falhou antes de terminar. Tente de novo em instantes."})


def main() -> None:
    porta = int(os.environ.get("PORT", PORTA))
    host = "0.0.0.0" if "PORT" in os.environ else "127.0.0.1"
    servidor = ThreadingHTTPServer((host, porta), Aplicacao)
    hoje = datetime.now().strftime("%Y-%m-%d")
    semana = (datetime.now() - timedelta(days=6)).strftime("%Y-%m-%d")
    print(f"LicitaBusca em http://{host}:{porta}")
    print(f"Período sugerido na tela: {semana} até {hoje}")
    try:
        servidor.serve_forever()
    except KeyboardInterrupt:
        print("\nEncerrado.")


if __name__ == "__main__":
    main()

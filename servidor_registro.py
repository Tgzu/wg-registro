"""
WG Transfer — Servidor de Registro Central
==========================================
Sobe no Railway (gratuito). Cada PC se registra aqui ao abrir o programa.
O PC principal lê a lista e enxerga todos automaticamente.

Variáveis de ambiente no Railway:
  REGISTRO_TOKEN  →  senha mestra (você define, ex: "wg-2025-secreto")

Deploy no Railway:
  1. Crie conta em railway.app
  2. New Project → Deploy from GitHub (ou suba este arquivo)
  3. Add Variable: REGISTRO_TOKEN = sua-senha-aqui
  4. Railway gera uma URL tipo: https://xxx.railway.app
"""

import os, json, time
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
import urllib.parse

REGISTRO_TOKEN = os.environ.get("REGISTRO_TOKEN", "wg-token-padrao")
TIMEOUT_S      = 90   # PC sumiu se não fez heartbeat em 90s

# Registro em memória: { nome → {ip, porta, tipo, ts} }
_pcs: dict = {}
_lock = __import__("threading").Lock()


def _limpar_expirados():
    agora = time.time()
    with _lock:
        expirados = [n for n, d in _pcs.items() if agora - d["ts"] > TIMEOUT_S]
        for n in expirados:
            del _pcs[n]


class Handler(BaseHTTPRequestHandler):
    server_version = "WGRegistro/1"

    def log_message(self, fmt, *args):
        print(f"[{time.strftime('%H:%M:%S')}] {fmt % args}")

    def _auth(self):
        return self.headers.get("X-Token", "") == REGISTRO_TOKEN

    def _json(self, code, data):
        body = json.dumps(data, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = urllib.parse.urlparse(self.path).path

        if path == "/ping":
            return self._json(200, {"ok": True, "msg": "Registro ativo"})

        if not self._auth():
            return self._json(401, {"ok": False, "erro": "Token inválido"})

        if path == "/lista":
            _limpar_expirados()
            agora = time.time()
            with _lock:
                lista = [
                    {
                        "nome":  nome,
                        "ip":    d["ip"],
                        "porta": d["porta"],
                        "tipo":  d["tipo"],       # "principal" ou "cliente"
                        "token_transfer": d["token_transfer"],
                        "visto_ha": int(agora - d["ts"]),
                    }
                    for nome, d in _pcs.items()
                ]
            return self._json(200, {"ok": True, "pcs": lista})

        return self._json(404, {"ok": False, "erro": "Rota não encontrada"})

    def do_POST(self):
        if not self._auth():
            return self._json(401, {"ok": False, "erro": "Token inválido"})

        path = urllib.parse.urlparse(self.path).path

        if path == "/registrar":
            length = int(self.headers.get("Content-Length", 0))
            body   = self.rfile.read(length)
            try:
                data = json.loads(body)
            except Exception:
                return self._json(400, {"ok": False, "erro": "JSON inválido"})

            nome           = str(data.get("nome", "")).strip()[:50]
            ip             = str(data.get("ip", "")).strip()
            porta          = int(data.get("porta", 8765))
            tipo           = str(data.get("tipo", "cliente"))   # principal | cliente
            token_transfer = str(data.get("token_transfer", ""))

            if not nome or not ip:
                return self._json(400, {"ok": False, "erro": "nome e ip obrigatórios"})

            with _lock:
                _pcs[nome] = {
                    "ip":             ip,
                    "porta":          porta,
                    "tipo":           tipo,
                    "token_transfer": token_transfer,
                    "ts":             time.time(),
                }

            print(f"  Registrado: {nome} ({tipo}) → {ip}:{porta}")
            return self._json(200, {"ok": True})

        if path == "/heartbeat":
            length = int(self.headers.get("Content-Length", 0))
            body   = self.rfile.read(length)
            try:
                data = json.loads(body)
                nome = str(data.get("nome", "")).strip()
            except Exception:
                return self._json(400, {"ok": False, "erro": "JSON inválido"})

            with _lock:
                if nome in _pcs:
                    _pcs[nome]["ts"] = time.time()

            return self._json(200, {"ok": True})

        if path == "/sair":
            length = int(self.headers.get("Content-Length", 0))
            body   = self.rfile.read(length)
            try:
                data = json.loads(body)
                nome = str(data.get("nome", "")).strip()
            except Exception:
                return self._json(400, {"ok": False, "erro": "JSON inválido"})

            with _lock:
                _pcs.pop(nome, None)

            print(f"  Saiu: {nome}")
            return self._json(200, {"ok": True})

        return self._json(404, {"ok": False, "erro": "Rota não encontrada"})


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8080))
    print("=" * 60)
    print("WG TRANSFER — SERVIDOR DE REGISTRO")
    print(f"Porta   : {port}")
    print(f"Token   : {'*' * len(REGISTRO_TOKEN)}")
    print("=" * 60)
    server = ThreadingHTTPServer(("0.0.0.0", port), Handler)
    server.serve_forever()

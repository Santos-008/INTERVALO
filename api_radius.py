
from logs_radius import configurar_logs
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs
from banco_radius import (
    inicializar,
    registrar_evento,
    autorizar_conexao,
    normalizar_mac
)
import json

from config import API_HOST as IP, API_PORT as PORTA, RADIUS_HOST as IP_RADIUS, exigir_producao


class API(BaseHTTPRequestHandler):

    timeout = 5

    @staticmethod
    def texto_seguro(valor):
        return isinstance(valor, str) and all(c.isprintable() for c in valor)

    def do_GET(self):
        if self.client_address[0] != IP_RADIUS:
            self.send_error(403)
            return

        rota = urlparse(self.path)

        if rota.path != "/saldo":
            self.send_error(404)
            return

        parametros = parse_qs(rota.query)
        usuario = parametros.get("usuario", [""])[0]
        mac = parametros.get("mac", [""])[0]

        if not usuario.strip() or len(usuario) > 128 or not self.texto_seguro(usuario):
            self.send_error(403)
            return

        try:
            mac = normalizar_mac(mac)

        except ValueError:
            print(
                f"[BLOQUEADO] {usuario} | MAC ausente ou invalido",
                flush=True
            )
            self.send_error(403)
            return

        try:
            saldo, motivo = autorizar_conexao(usuario, mac)

        except Exception as erro:
            print(f"[ERRO] {erro}", flush=True)
            self.send_error(503)
            return

        print(
            f"[AUTORIZACAO] {usuario} | "
            f"MAC: {mac} | Saldo autorizado: {saldo}s",
            flush=True
        )

        if saldo <= 0:
            print(
                f"[BLOQUEADO] {usuario} | "
                f"MAC: {mac} | {motivo}",
                flush=True
            )
            self.send_error(403)
            return

        resposta = {
            "reply:Session-Timeout": {
                "op": ":=",
                "value": [saldo]
            }
        }

        dados = json.dumps(resposta).encode("utf-8")

        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(dados)))
        self.end_headers()
        self.wfile.write(dados)

    def do_POST(self):
        if self.client_address[0] != IP_RADIUS:
            self.send_error(403)
            return

        if urlparse(self.path).path != "/accounting":
            self.send_error(404)
            return

        try:
            tamanho = int(
                self.headers.get("Content-Length", "0")
            )

            if not 0 < tamanho <= 65536:
                self.send_error(400)
                return

            conteudo = self.rfile.read(tamanho)
            evento = json.loads(conteudo.decode("utf-8"))

            if not isinstance(evento, dict):
                self.send_error(400)
                return

            for nome in ("User-Name", "Acct-Unique-Session-Id"):
                atributo = evento.get(nome, {})
                if not isinstance(atributo, dict):
                    raise ValueError("Atributo invalido")
                valores = atributo.get("value", [])
                if not isinstance(valores, list) or any(
                    not self.texto_seguro(v) for v in valores
                ):
                    raise ValueError("Atributo invalido")

            registrar_evento(evento)

        except (ValueError, UnicodeError, TypeError, AttributeError):
            self.send_error(400)
            return

        except Exception as erro:
            print(
                f"[ERRO ACCOUNTING] {erro}",
                flush=True
            )
            self.send_error(503)
            return

        self.send_response(204)
        self.end_headers()


if __name__ == "__main__":
    exigir_producao()
    configurar_logs("api_radius")
    inicializar()

    print(
        f"API RADIUS iniciada em {IP}:{PORTA}",
        flush=True
    )

    ThreadingHTTPServer((IP, PORTA), API).serve_forever()

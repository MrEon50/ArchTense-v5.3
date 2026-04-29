import json
import urllib.request
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer, ThreadingHTTPServer
from pathlib import Path
import sys
import time
from datetime import datetime

MAX_REQUEST_SIZE = 1_048_576  # 1 MB limit

# Importujemy główny rdzeń systemu
from state import CLAState, CLADynamics
from engram import EngramMemory, ollama_embed
from consciousness import ConsciousnessCenter
from bridge import FrictionEstimator, CLABridge
from anchor_memory import AnchorMemory
from language_guard import LanguageGuard
from active_reflection import ActiveReflection

class CLASystemWrapper:
    def __init__(self):
        self._lock = threading.Lock()
        self.dynamics = CLADynamics()
        self.engram = EngramMemory(
            dim=1024,
            short_term_size=16,
            long_term_path=Path("engram_ltm.json")
        )
        self.engram.set_encoder(lambda t: ollama_embed(t, model="mxbai-embed-large:latest"))
        self.consciousness = ConsciousnessCenter()
        self.friction_est = FrictionEstimator()
        self.bridge = CLABridge(model="ArchTense:latest", max_tokens=4000)
        
        # Nowe komponenty v5.0
        self.anchor = AnchorMemory()
        self.lang_guard = LanguageGuard(self.anchor)
        self.reflection = ActiveReflection(self.anchor)
        self.start_time = time.time()

    def get_temporal_context(self, cla_state) -> str:
        """Generuje informację o czasie i grawitacji dla systemu."""
        now = datetime.now()
        elapsed = time.time() - self.start_time
        mins, secs = divmod(int(elapsed), 60)
        
        # Dane grawitacyjne
        drift = cla_state.ontological_drift
        gravity = cla_state.gravity
        
        gravity_info = ""
        if gravity > 0.05:
            gravity_info = (f"\n[OSTRZEŻENIE GRAWITACYJNE]\n"
                            f"- Wykryto silny dryf ontologiczny: {drift:.2f}\n"
                            f"- Siła przyciągania faktów (G): {gravity:.2f}\n"
                            f"- STATUS: Twoja filozofia traci kontakt z rzeczywistością. Wymagana synchronizacja z danymi systemowymi.\n")
        
        return (f"\n[ZMYSŁ CZASU]\n"
                f"- Data i godzina systemowa: {now.strftime('%Y-%m-%d %H:%M:%S')}\n"
                f"- Czas trwania obecnej sesji: {mins}m {secs}s\n"
                f"{gravity_info}\n"
                f"(Uwaga systemowa: Powyższe dane są tylko do Twojej wewnętrznej wiadomości. NIE witaj się nimi ani nie podawaj daty i godziny na początku swojej odpowiedzi.)\n")

    def process(self, user_input: str, model_override: str = None) -> dict:
        with self._lock:
            if model_override:
                self.bridge.model = model_override
                
            # 1. Język i Klasyfikacja
            self.lang_guard.detect_and_update(user_input)
            sigma = self.friction_est.estimate(user_input)
            
            # 2. Dynamika i Pamięć
            cla_state = self.dynamics.step(*sigma, dt=1.0)
            q_vec = self.engram.embed(user_input)
            engram_result = self.engram.lookup(user_input, phase=cla_state.phase())
            
            # 3. Integracja Świadomości
            ctx = self.consciousness.integrate(user_input, cla_state, engram_result, 
                                              anchor=self.anchor, query_vec=q_vec)
            
            # 4. Iniekcja Tożsamości i Chat
            identity_inj = self.anchor.get_injection()
            lang_inj = self.lang_guard.get_constraint_prompt(self.anchor.data["user_facts"]["preferred_language"])
            time_inj = self.get_temporal_context(cla_state)
            full_extra = f"{identity_inj}\n{lang_inj}\n{time_inj}"
            
            response = self.bridge.chat(user_input, ctx, extra_ctx=full_extra)
            
            self.engram.encode_to_stm(user_input, {"role": "user", "phase": cla_state.phase()})
            self.engram.encode_to_stm(response[:600], {"role": "assistant", "phase": cla_state.phase()})
            self.engram.save_ltm()
            
            # 5. Refleksja i Hipokamp (Destylacja)
            if self.reflection.should_distill(cla_state, engram_result):
                self.reflection.process_response(response)
            
            return {
                "response": response,
                "state": {
                    "phase": cla_state.phase(),
                    "V": cla_state.V,
                    "S": cla_state.S,
                    "F_aff": cla_state.F_aff,
                    "F_cog": cla_state.F_cog,
                    "F_axio": cla_state.F_axio
                }
            }

print("Ładowanie rdzenia ArchTense...")
archtense_system = CLASystemWrapper()
print("System załadowany pomyślnie!")

def get_ollama_models():
    try:
        req = urllib.request.Request("http://localhost:11434/api/tags")
        with urllib.request.urlopen(req, timeout=5) as response:
            data = json.loads(response.read().decode('utf-8'))
            return [m["name"] for m in data.get("models", [])]
    except Exception:
        return ["ArchTense:latest"]

class ArchTenseServer(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/":
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            try:
                with open("index.html", "rb") as f:
                    self.wfile.write(f.read())
            except Exception:
                self.wfile.write(b"<h1>Brak pliku index.html. Skontaktuj sie z AI.</h1>")
                
        elif self.path == "/api/models":
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            models = get_ollama_models()
            self.wfile.write(json.dumps({"models": models}).encode('utf-8'))
            
        elif self.path == "/api/hardware":
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            
            cpu_usage = 0
            ram_usage = 0
            try:
                import psutil
                cpu_usage = psutil.cpu_percent(interval=None)
                ram_usage = psutil.virtual_memory().percent
            except ImportError:
                pass
                
            self.wfile.write(json.dumps({"cpu": cpu_usage, "ram": ram_usage}).encode('utf-8'))
            
        elif self.path == "/v1/models":
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.end_headers()
            self.wfile.write(json.dumps({
                "object": "list",
                "data": [{"id": "ArchTense-Full", "object": "model", "owned_by": "ArchTense-Project"}]
            }).encode('utf-8'))
        else:
            self.send_response(404)
            self.end_headers()

    def do_OPTIONS(self):
        self.send_response(200)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "POST, GET, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization")
        self.end_headers()
            
    def do_POST(self):
        # Walidacja rozmiaru żądania
        content_length = int(self.headers.get('Content-Length', 0))
        if content_length > MAX_REQUEST_SIZE:
            self.send_response(413)
            self.end_headers()
            self.wfile.write(b'{"error": "Request too large"}')
            return
            
        if self.path == "/api/chat_stream":
            post_data = self.rfile.read(content_length)
            req = json.loads(post_data.decode('utf-8'))
            
            message = req.get("message", "").strip()
            if not message:
                self.send_response(400)
                self.end_headers()
                self.wfile.write(b'{"error": "Empty message"}')
                return
            
            model = req.get("model", "ArchTense:latest")
            
            print(f"\n[USER]: {message}")
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream; charset=utf-8")
            self.send_header("Cache-Control", "no-cache")
            self.send_header("Connection", "keep-alive")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.end_headers()
            
            # Obliczenia CLA i RAG (chronione blokadą)
            with archtense_system._lock:
                archtense_system.bridge.model = model
                archtense_system.lang_guard.detect_and_update(message)
                
                sigma = archtense_system.friction_est.estimate(message)
                cla_state = archtense_system.dynamics.step(*sigma, dt=1.0)
                
                q_vec = archtense_system.engram.embed(message)
                engram_result = archtense_system.engram.lookup(message, phase=cla_state.phase())
                
                ctx = archtense_system.consciousness.integrate(message, cla_state, engram_result,
                                                              anchor=archtense_system.anchor,
                                                              query_vec=q_vec)
                
                # Wstrzyknięcie Tożsamości
                identity_inj = archtense_system.anchor.get_injection()
                lang_inj = archtense_system.lang_guard.get_constraint_prompt(archtense_system.anchor.data["user_facts"]["preferred_language"])
                time_inj = archtense_system.get_temporal_context(cla_state)
                extra_ctx = f"{identity_inj}\n{lang_inj}\n{time_inj}"
            
            # Wysłanie odczytów CLA od razu do UI
            state_data = {
                "type": "state",
                "state": {
                    "phase": cla_state.phase(),
                    "V": cla_state.V,
                    "S": cla_state.S,
                    "F_aff": cla_state.F_aff,
                    "F_cog": cla_state.F_cog,
                    "F_axio": cla_state.F_axio
                }
            }
            self.wfile.write(f"data: {json.dumps(state_data)}\n\n".encode('utf-8'))
            self.wfile.flush()
            
            # Strumieniowanie tekstu z LLM
            print("[ARCHTENSE]: ", end="", flush=True)
            full_reply = ""
            try:
                for chunk in archtense_system.bridge.chat_stream(message, ctx, extra_ctx=extra_ctx):
                    full_reply += chunk
                    print(chunk, end="", flush=True)
                    chunk_data = {"type": "chunk", "content": chunk}
                    self.wfile.write(f"data: {json.dumps(chunk_data)}\n\n".encode('utf-8'))
                    self.wfile.flush()
            except (BrokenPipeError, ConnectionResetError):
                print("\n[STOP]: Generowanie przerwane przez użytkownika.")
            print("\n")
            
            # Natychmiastowy sygnał zakończenia dla UI (by sformatowało Markdown bez opóźnień)
            try:
                self.wfile.write(b"data: {\"type\": \"done\"}\n\n")
                self.wfile.flush()
            except (BrokenPipeError, ConnectionResetError):
                pass
            
            # Aktualizuj historię bridge (assistant reply)
            if full_reply:
                archtense_system.bridge.history.append({"role": "assistant", "content": full_reply})
                max_h = archtense_system.bridge.max_history
                if len(archtense_system.bridge.history) > max_h:
                    archtense_system.bridge.history = archtense_system.bridge.history[-(max_h - 2):]
            
            # Konsolidacja semantyczna i ewolucja aksjomatów
            if "[AKSJOMAT:" in full_reply:
                try:
                    import re
                    new_axiom = re.search(r"\[AKSJOMAT:\s*(.*?)\]", full_reply).group(1)
                    with archtense_system._lock:
                        with open("axioms.json", "r+", encoding="utf-8") as f:
                            data = json.load(f)
                            axioms = data.get("axioms", [])
                            # Limit aksjomatów do 25 (FIFO)
                            if new_axiom not in axioms:
                                if len(axioms) >= 25:
                                    axioms.pop(3)  # Zachowaj 3 pierwsze (rdzenne)
                                axioms.append(new_axiom)
                                data["evolution_logs"].append(f"Nowy aksjomat dodany przez ArchTense: {new_axiom}")
                                f.seek(0)
                                json.dump(data, f, ensure_ascii=False, indent=2)
                                f.truncate()
                                print(f"[EWOLUCJA]: ArchTense ogłosił nowy aksjomat: {new_axiom}")
                except Exception as e:
                    print(f"[BŁĄD EWOLUCJI AKSJOMATU]: {e}")

            # Refleksja v5.0 i Brama Hipokampa
            print("[DEBUG] Wchodze w Refleksje")
            try:
                with archtense_system._lock:
                    if archtense_system.reflection.should_distill(cla_state, engram_result):
                        archtense_system.reflection.process_response(full_reply)
                    else:
                        if "[AKSJOMAT:" in full_reply or "[PRAWDA:" in full_reply:
                            archtense_system.reflection.process_response(full_reply)

                    meta_u = {"role": "user", "phase": cla_state.phase(), "type": "essence"}
                    meta_a = {"role": "assistant", "phase": cla_state.phase(), "type": "distilled_truth"}
                    
                    print("[DEBUG] encode_to_stm user")
                    archtense_system.engram.encode_to_stm(message, meta_u)
                    print("[DEBUG] encode_to_stm assistant")
                    archtense_system.engram.encode_to_stm(full_reply[:1000], meta_a)
                    print("[DEBUG] save_ltm")
                    archtense_system.engram.save_ltm()
            except Exception as e:
                import traceback
                print(f"[DEBUG] ERROR w bloku konsolidacji: {e}")
                traceback.print_exc()
            
        elif self.path == "/v1/chat/completions":
            post_data = self.rfile.read(content_length)
            req = json.loads(post_data.decode('utf-8'))
            
            messages = req.get("messages", [])
            last_message = ""
            for msg in reversed(messages):
                if msg["role"] == "user":
                    last_message = msg["content"]
                    break
                    
            print(f"\n[USER via Chatbox]: {last_message}")
            result = archtense_system.process(last_message)
            print(f"[ARCHTENSE]: {result['response'][:100]}...\n")
            
            resp = {
                "id": "chatcmpl-123",
                "object": "chat.completion",
                "created": 1677652288,
                "model": "ArchTense-Full",
                "choices": [{
                    "index": 0,
                    "message": {
                        "role": "assistant",
                        "content": result["response"],
                    },
                    "finish_reason": "stop"
                }]
            }
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.end_headers()
            self.wfile.write(json.dumps(resp).encode('utf-8'))

if __name__ == "__main__":
    import socket
    port = 8000
    try:
        server = ThreadingHTTPServer(('0.0.0.0', port), ArchTenseServer)
        print(f"=====================================================")
        print(f"  ArchTense v5.3 - KOGNITYWNY SERWER AKTYWNY")
        print(f"  Adres: http://localhost:{port}")
        print(f"=====================================================")
        server.serve_forever()
    except OSError as e:
        if e.errno == 98 or e.errno == 10048:
            print(f"\n[BŁĄD KRYTYCZNY]: Port {port} jest już zajęty!")
            print("Upewnij się, że inne wystąpienie ArchTense nie jest uruchomione.")
        else:
            print(f"\n[BŁĄD SERWERA]: {e}")
    except KeyboardInterrupt:
        print("\n[ZAMYKANIE]: Serwer zatrzymany przez użytkownika.")
        sys.exit(0)

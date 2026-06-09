import asyncio
import json
import websockets
import curses

class CyberGridClient:
    def __init__(self, stdscr, uri):
        self.stdscr = stdscr
        self.uri = uri
        self.ws = None
        
        self.player_id = None
        self.grid_state = {}
        self.players_state = {}
        self.cooldown_remaining = 0.0
        self.infection_timer = 2.0
        self.logs = []
        
        # Stany UI
        self.ui_state = "SETUP" 
        self.menu_idx = 0
        self.input_buffer = ""
        self.target_x = 0
        self.target_y = 0
        self.game_over_data = None

        self.classes_list = ["Hacker", "Brute", "Ghost"]
        self.colors_list = [
            ("Czerwony", "red"), ("Zielony", "green"), ("Żółty", "yellow"),
            ("Fioletowy", "magenta"), ("Błękitny", "cyan"), ("Biały", "white")
        ]
        self.node_actions = ["Atakuj", "Wzmocnij (Leczenie)", "Anuluj"]

        curses.start_color()
        curses.use_default_colors()
        
        curses.init_pair(1, curses.COLOR_BLUE, -1)
        curses.init_pair(2, curses.COLOR_RED, -1)
        curses.init_pair(3, curses.COLOR_GREEN, -1)
        curses.init_pair(4, curses.COLOR_YELLOW, -1)
        curses.init_pair(5, curses.COLOR_MAGENTA, -1)
        curses.init_pair(6, curses.COLOR_CYAN, -1)
        curses.init_pair(7, curses.COLOR_WHITE, -1)

        curses.init_pair(10, curses.COLOR_BLACK, curses.COLOR_CYAN)
        curses.init_pair(11, curses.COLOR_BLACK, curses.COLOR_YELLOW)
        
        self.color_map = {
            "blue": 1, "red": 2, "green": 3, "yellow": 4, 
            "magenta": 5, "cyan": 6, "white": 7
        }

    def add_log(self, msg):
        self.logs.append(msg)
        if len(self.logs) > 5: self.logs.pop(0)

    def draw_ui(self):
        self.stdscr.erase()
        max_y, max_x = self.stdscr.getmaxyx()
        
        if max_y < 15 or max_x < 70:
            self.stdscr.addstr(0, 0, "Powiększ okno terminala!")
            self.stdscr.refresh()
            return

        # --- EKRAN KOŃCOWY ---
        if self.ui_state == "GAME_OVER":
            center_y = max_y // 2
            winner_name = self.game_over_data.get("winner_name", "Ktoś")
            winner_count = self.game_over_data.get("winner_count", 0)
            stats = self.game_over_data.get("stats", [])
            
            # Pobierz dane lokalnego gracza
            me = self.players_state.get(self.player_id, {})
            my_name = me.get("name", "Ty")
            
            # Znajdź wynik aktualnego gracza w liście statystyk (jeśli go nie ma, znaczy że miał 0 węzłów)
            my_count = 0
            for st in stats:
                if st['name'] == my_name:
                    my_count = st['count']
                    break
            
            title = "!!! KONIEC GRY !!!"
            sub = f"Zwycięzca: {winner_name} (Przejęto {winner_count} węzłów)"
            
            self.stdscr.addstr(max(0, center_y - 6), (max_x - len(title)) // 2, title, curses.color_pair(2) | curses.A_BOLD)
            self.stdscr.addstr(max(0, center_y - 4), (max_x - len(sub)) // 2, sub, curses.color_pair(3) | curses.A_BOLD)
            
            self.stdscr.addstr(max(0, center_y - 2), (max_x - 15) // 2, "WYNIKI KOŃCOWE:", curses.A_UNDERLINE)
            
            # Wyświetlamy tylko zwycięzcę i nas samych (jeśli nie wygraliśmy, pokażemy 2 linijki)
            winner_line = f"[ZWYCIĘZCA] {winner_name}: {winner_count} węzłów"
            self.stdscr.addstr(max(0, center_y), (max_x - len(winner_line)) // 2, winner_line, curses.color_pair(4))
            
            if winner_name != my_name:
                my_line = f"[TWÓJ WYNIK] {my_name}: {my_count} węzłów"
                self.stdscr.addstr(max(0, center_y + 1), (max_x - len(my_line)) // 2, my_line, curses.A_BOLD)
                offset = 2
            else:
                offset = 1
                
            exit_msg = "Nowa runda rozpocznie się automatycznie... (Wciśnij 'Q' aby wyjść z gry)"
            self.stdscr.addstr(max(0, center_y + offset + 3), (max_x - len(exit_msg)) // 2, exit_msg, curses.color_pair(4) | curses.A_BLINK)
            
            self.stdscr.refresh()
            return

        # --- NORMALNY INTERFEJS GRY ---
        me = self.players_state.get(self.player_id, {}) if self.player_id else {}
        my_name = str(me.get("name", "Łączenie...")) if me.get("name_set") else "(Brak)"
        my_class = str(me.get("class", "Brak")).capitalize() if me.get("class_set") else "(Brak)"
        my_color = str(me.get("color", "Brak")).capitalize() if me.get("color_set") else "(Brak)"
        is_ready = me.get("name_set") and me.get("class_set") and me.get("color_set")

        cd_str = f"READY" if self.cooldown_remaining == 0 else f"CD: {self.cooldown_remaining:.1f}s"
        header = f" GRACZ: {my_name:<10} | KLASA: {my_class:<8} | {cd_str:<10} "
        self.stdscr.addstr(0, 0, "=" * (max_x - 1))
        self.stdscr.addstr(1, 2, header, curses.A_BOLD)
        self.stdscr.addstr(2, 0, "=" * (max_x - 1))

        self.stdscr.addstr(4, 2, "--- CYBER GRID ---")
        for y in range(4):
            for x in range(4):
                node_id = f"{x}_{y}"
                node = self.grid_state.get(node_id)
                if node:
                    owner_id = node['owner']
                    if owner_id:
                        owner_data = self.players_state.get(owner_id, {})
                        owner_name = str(owner_data.get("name", owner_id))[:5]
                        owner_color_name = owner_data.get("color", "white")
                        
                        if node.get('is_infecting'):
                            owner_display = f"{owner_name}({self.infection_timer:.1f})"
                        else:
                            owner_display = f"{owner_name}(---)"
                            
                        node_color = curses.color_pair(self.color_map.get(owner_color_name, 7))
                    else:
                        owner_display = "NEUTRAL"
                        node_color = curses.color_pair(1)
                    
                    if self.ui_state in ["GRID_SELECT", "NODE_MENU"] and x == self.target_x and y == self.target_y:
                        cell_str = f">{node_id}|{owner_display:^9}|HP:{node['defense']:<3}<"
                        self.stdscr.addstr(6 + y*2, 1 + x*22, cell_str, curses.color_pair(11) | curses.A_BOLD)
                    else:
                        cell_str = f"[{node_id}|{owner_display:^9}|HP:{node['defense']:<3}] "
                        self.stdscr.addstr(6 + y*2, 2 + x*22, cell_str, node_color)

        menu_x = min(95, max_x - 30)
        
        if self.ui_state == "SETUP":
            self.stdscr.addstr(4, menu_x, "--- MENU STARTOWE ---")
            setup_items = [
                f"1. Nick : {my_name}",
                f"2. Klasa: {my_class}",
                f"3. Kolor: {my_color}",
                "-> WEJDŹ DO GRY <-" if is_ready else "-> (Wymagana Konfiguracja) <-",
                "Wyjście"
            ]
            for idx, label in enumerate(setup_items):
                attr = curses.color_pair(10) if idx == self.menu_idx else curses.A_NORMAL
                self.stdscr.addstr(6 + idx, menu_x, f" {label:<25} ", attr)
                
        elif self.ui_state == "CLASS_SELECT":
            self.stdscr.addstr(4, menu_x, "--- WYBIERZ KLASĘ ---")
            for idx, label in enumerate(self.classes_list):
                attr = curses.color_pair(10) if idx == self.menu_idx else curses.A_NORMAL
                self.stdscr.addstr(6 + idx, menu_x, f" {label:<25} ", attr)

        elif self.ui_state == "COLOR_SELECT":
            self.stdscr.addstr(4, menu_x, "--- WYBIERZ KOLOR ---")
            for idx, (label, color_val) in enumerate(self.colors_list):
                attr = curses.color_pair(10) if idx == self.menu_idx else curses.color_pair(self.color_map[color_val])
                self.stdscr.addstr(6 + idx, menu_x, f" {label:<25} ", attr)

        elif self.ui_state == "NODE_MENU":
            self.stdscr.addstr(4, menu_x, f"--- AKCJE: {self.target_x}_{self.target_y} ---")
            for idx, label in enumerate(self.node_actions):
                attr = curses.color_pair(10) if idx == self.menu_idx else curses.A_NORMAL
                self.stdscr.addstr(6 + idx, menu_x, f" {label:<25} ", attr)
                
        elif self.ui_state == "GRID_SELECT":
            self.stdscr.addstr(4, menu_x, "--- INFO ---")
            self.stdscr.addstr(6, menu_x, "Wybierz węzeł strzałkami.")
            self.stdscr.addstr(7, menu_x, "Wciśnij ENTER aby wybrać akcję.")

        log_start_y = max_y - 8
        self.stdscr.addstr(log_start_y, 0, "-" * (max_x - 1))
        for i, log in enumerate(self.logs):
            self.stdscr.addstr(log_start_y + 1 + i, 2, f"> {log}")

        self.stdscr.addstr(max_y - 2, 0, "=" * (max_x - 1))
        if self.ui_state == "TYPING_NAME":
            prompt = f"Wpisz nowy nick i wciśnij ENTER: {self.input_buffer}"
            self.stdscr.addstr(max_y - 1, 2, prompt[:max_x-4], curses.A_BOLD)
        else:
            hints = "[Strzałki] Nawigacja   [ENTER] Wybierz   [Ctrl+C] Wyjście"
            self.stdscr.addstr(max_y - 1, 2, hints)

        self.stdscr.refresh()

    async def render_loop(self):
        self.stdscr.nodelay(True)
        while True:
            if self.cooldown_remaining > 0: self.cooldown_remaining = max(0.0, self.cooldown_remaining - 0.1)
            if self.infection_timer > 0: self.infection_timer = max(0.0, self.infection_timer - 0.1)

            try:
                key = self.stdscr.getch()
                if key != curses.ERR:
                    await self.handle_input(key)
            except curses.error: pass

            self.draw_ui()
            await asyncio.sleep(0.1)

    async def handle_input(self, key):
        if self.ui_state == "GAME_OVER":
            if key in [ord('q'), ord('Q')]:
                await self.ws.close()
            return

        me = self.players_state.get(self.player_id, {})

        if self.ui_state == "TYPING_NAME":
            if key in [curses.KEY_ENTER, 10, 13]:
                if self.input_buffer.strip():
                    await self.ws.send(json.dumps({"action": "SET_NAME", "name": self.input_buffer.strip()}))
                self.input_buffer = ""
                self.ui_state = "SETUP"
                self.menu_idx = 0
            elif key in [curses.KEY_BACKSPACE, 8, 127]:
                self.input_buffer = self.input_buffer[:-1]
            elif 32 <= key <= 126:
                self.input_buffer += chr(key)
            return

        if self.ui_state == "SETUP":
            if key == curses.KEY_UP: self.menu_idx = max(0, self.menu_idx - 1)
            elif key == curses.KEY_DOWN: self.menu_idx = min(4, self.menu_idx + 1)
            elif key in [curses.KEY_ENTER, 10, 13]:
                if self.menu_idx == 0 and not me.get("name_set"):
                    self.ui_state = "TYPING_NAME"
                    self.input_buffer = ""
                elif self.menu_idx == 1 and not me.get("class_set"):
                    self.ui_state = "CLASS_SELECT"
                    self.menu_idx = 0
                elif self.menu_idx == 2 and not me.get("color_set"):
                    self.ui_state = "COLOR_SELECT"
                    self.menu_idx = 0
                elif self.menu_idx == 3:
                    if me.get("name_set") and me.get("class_set") and me.get("color_set"):
                        self.ui_state = "GRID_SELECT"
                        self.target_x, self.target_y = 0, 0
                    else:
                        self.add_log("BŁĄD: Ukończ konfigurację postaci (Nick, Klasa, Kolor)!")
                elif self.menu_idx == 4:
                    await self.ws.close()
            return

        if self.ui_state == "CLASS_SELECT":
            if key == curses.KEY_UP: self.menu_idx = max(0, self.menu_idx - 1)
            elif key == curses.KEY_DOWN: self.menu_idx = min(len(self.classes_list) - 1, self.menu_idx + 1)
            elif key in [curses.KEY_ENTER, 10, 13]:
                cls_name = self.classes_list[self.menu_idx].lower()
                await self.ws.send(json.dumps({"action": "SET_CLASS", "class": cls_name}))
                self.ui_state = "SETUP"
                self.menu_idx = 1
            return

        if self.ui_state == "COLOR_SELECT":
            if key == curses.KEY_UP: self.menu_idx = max(0, self.menu_idx - 1)
            elif key == curses.KEY_DOWN: self.menu_idx = min(len(self.colors_list) - 1, self.menu_idx + 1)
            elif key in [curses.KEY_ENTER, 10, 13]:
                color_val = self.colors_list[self.menu_idx][1]
                await self.ws.send(json.dumps({"action": "SET_COLOR", "color": color_val}))
                self.ui_state = "SETUP"
                self.menu_idx = 2
            return

        if self.ui_state == "GRID_SELECT":
            if key == curses.KEY_UP: self.target_y = max(0, self.target_y - 1)
            elif key == curses.KEY_DOWN: self.target_y = min(3, self.target_y + 1)
            elif key == curses.KEY_LEFT: self.target_x = max(0, self.target_x - 1)
            elif key == curses.KEY_RIGHT: self.target_x = min(3, self.target_x + 1)
            elif key in [curses.KEY_ENTER, 10, 13]:
                self.ui_state = "NODE_MENU"
                self.menu_idx = 0
            return

        if self.ui_state == "NODE_MENU":
            if key == curses.KEY_UP: self.menu_idx = max(0, self.menu_idx - 1)
            elif key == curses.KEY_DOWN: self.menu_idx = min(len(self.node_actions) - 1, self.menu_idx + 1)
            elif key in [curses.KEY_ENTER, 10, 13]:
                selected = self.node_actions[self.menu_idx]
                target_id = f"{self.target_x}_{self.target_y}"
                
                if selected == "Atakuj":
                    await self.ws.send(json.dumps({"action": "ATTACK", "target": target_id}))
                elif selected == "Wzmocnij (Leczenie)":
                    await self.ws.send(json.dumps({"action": "HEAL", "target": target_id}))
                
                self.ui_state = "GRID_SELECT"
            return

    async def receive_messages(self):
        try:
            async for message in self.ws:
                data = json.loads(message)
                msg_type = data.get("type")

                if msg_type == "welcome":
                    self.player_id = data.get("player_id")
                    self.add_log("Zalogowano do systemu.")
                elif msg_type == "state":
                    self.grid_state = data.get("grid")
                    self.players_state = data.get("players")
                elif msg_type == "event":
                    self.add_log(data.get("message"))
                elif msg_type == "error":
                    self.add_log(f"[BŁĄD] {data.get('message')}")
                elif msg_type == "cooldown":
                    self.cooldown_remaining = data.get("duration")
                elif msg_type == "infection_tick":
                    self.infection_timer = 2.0
                elif msg_type == "game_over":
                    self.ui_state = "GAME_OVER"
                    self.game_over_data = data
                elif msg_type == "game_restart":
                    if self.ui_state == "GAME_OVER":
                        self.ui_state = "GRID_SELECT"
                        self.target_x, self.target_y = 0, 0
                        
        except websockets.exceptions.ConnectionClosed:
            self.add_log("[SYSTEM] Rozłączono z serwerem.")

    async def start(self):
        try:
            async with websockets.connect(self.uri) as ws:
                self.ws = ws
                render_task = asyncio.create_task(self.render_loop())
                recv_task = asyncio.create_task(self.receive_messages())
                
                await asyncio.wait([render_task, recv_task], return_when=asyncio.FIRST_COMPLETED)
                render_task.cancel()
        except (ConnectionRefusedError, OSError):
            self.stdscr.erase()
            self.stdscr.addstr(2, 2, "[BŁĄD KRYTYCZNY]", curses.A_BOLD | curses.color_pair(2))
            self.stdscr.addstr(4, 2, "Nie można połączyć z serwerem na porcie 8765.")
            self.stdscr.addstr(5, 2, "Upewnij się, że najpierw uruchomiłeś: python3 server.py")
            self.stdscr.addstr(7, 2, "Wciśnij dowolny klawisz, aby wyjść...")
            self.stdscr.refresh()
            self.stdscr.nodelay(False)
            self.stdscr.getch()

def main(stdscr):
    curses.curs_set(0)
    client = CyberGridClient(stdscr, "ws://localhost:8765")
    asyncio.run(client.start())

if __name__ == "__main__":
    curses.wrapper(main)
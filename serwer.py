import asyncio
import json
import logging
import random
import uuid
import time
import websockets
from websockets.exceptions import ConnectionClosed

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')

CLASSES = {
    "hacker": {"name": "Hacker", "dmg": (15, 25), "cd": 1.0, "desc": "Szybki atak"},
    "brute": {"name": "Brute", "dmg": (40, 60), "cd": 3.0, "desc": "Duże obrażenia"},
    "ghost": {"name": "Ghost", "dmg": (20, 35), "cd": 1.5, "desc": "Zbalansowany"}
}

ALLOWED_COLORS = ["red", "green", "yellow", "magenta", "cyan", "white"]

class Player:
    def __init__(self, p_id):
        self.id = p_id
        self.name = p_id
        self.p_class = None
        self.color = None
        self.cooldown_until = 0.0
        
        self.name_set = False
        self.class_set = False
        self.color_set = False

    def is_ready(self):
        return self.name_set and self.class_set and self.color_set

    def to_dict(self):
        return {
            "id": self.id, "name": self.name, "class": self.p_class, "color": self.color,
            "name_set": self.name_set, "class_set": self.class_set, "color_set": self.color_set
        }

class Node:
    def __init__(self, x: int, y: int):
        self.id = f"{x}_{y}"
        self.x = x
        self.y = y
        self.owner = None
        self.defense = 100
        self.is_infecting = False
        self.lock = asyncio.Lock()

    def to_dict(self):
        return {
            "id": self.id, "owner": self.owner,
            "defense": self.defense, "is_infecting": self.is_infecting
        }

class CyberGridServer:
    def __init__(self):
        self.clients = {}
        self.grid = {f"{x}_{y}": Node(x, y) for x in range(4) for y in range(4)}
        self.is_game_over = False
        self.infection_task = asyncio.create_task(self.passive_infection_loop())

    def get_neighbors(self, node: Node):
        neighbors = []
        for dx, dy in [(0, 1), (0, -1), (1, 0), (-1, 0)]:
            n_id = f"{node.x + dx}_{node.y + dy}"
            if n_id in self.grid: neighbors.append(self.grid[n_id])
        return neighbors

    async def passive_infection_loop(self):
        while True:
            await asyncio.sleep(2.0)
            if self.is_game_over:
                continue

            updates = False
            infectors = [n for n in self.grid.values() if n.owner and n.is_infecting]
            
            for infector in infectors:
                valid_targets = [n for n in self.get_neighbors(infector) if n.owner != infector.owner and n.defense > 30]
                if not valid_targets:
                    infector.is_infecting = False
                    updates = True
                else:
                    for neighbor in valid_targets:
                        async with neighbor.lock:
                            neighbor.defense = max(30, neighbor.defense - random.randint(3, 8))
                            updates = True

            await self.broadcast({"type": "infection_tick"})
            if updates: await self.send_state()

    async def reset_game(self):
        """Czeka 8 sekund, czyści siatkę i wznawia grę."""
        await asyncio.sleep(8.0)
        
        for node in self.grid.values():
            async with node.lock:
                node.owner = None
                node.defense = 100
                node.is_infecting = False
                
        self.is_game_over = False
        await self.broadcast({"type": "event", "message": "♻️ Siatka została zresetowana! Zaczynamy nową rundę!"})
        await self.broadcast({"type": "game_restart"})
        await self.send_state()

    async def check_win_condition(self):
        if self.is_game_over:
            return

        counts = {}
        for node in self.grid.values():
            if node.owner:
                counts[node.owner] = counts.get(node.owner, 0) + 1
        
        total_nodes = len(self.grid)
        winner_id = None
        
        for p_id, count in counts.items():
            if count / total_nodes > 0.75:
                winner_id = p_id
                break
                
        if winner_id:
            self.is_game_over = True
            
            stats_list = []
            id_to_name = {p.id: p.name for p in self.clients.values()}
            for p_id, count in counts.items():
                stats_list.append({"name": id_to_name.get(p_id, "Nieznany"), "count": count})
            
            stats_list.sort(key=lambda x: x["count"], reverse=True)
            winner_name = id_to_name.get(winner_id, winner_id)
            
            await self.broadcast({
                "type": "game_over",
                "winner_name": winner_name,
                "winner_count": counts[winner_id],
                "stats": stats_list
            })
            
            # Uruchomienie resetu w tle
            asyncio.create_task(self.reset_game())

    async def broadcast(self, message: dict, exclude=None):
        if not self.clients: return
        msg_str = json.dumps(message)
        tasks = [asyncio.create_task(ws.send(msg_str)) for ws in self.clients if ws != exclude]
        if tasks: await asyncio.gather(*tasks, return_exceptions=True)

    async def send_state(self, ws=None):
        state_msg = {
            "type": "state",
            "grid": {n_id: node.to_dict() for n_id, node in self.grid.items()},
            "players": {p.id: p.to_dict() for p in self.clients.values()}
        }
        if ws: await ws.send(json.dumps(state_msg))
        else: await self.broadcast(state_msg)

    async def handle_action(self, player: Player, data: dict, ws):
        if self.is_game_over:
            await ws.send(json.dumps({"type": "error", "message": "Oczekuj na zresetowanie siatki..."}))
            return

        if not player.is_ready():
            await ws.send(json.dumps({"type": "error", "message": "Musisz najpierw ukończyć konfigurację postaci!"}))
            return

        action = data.get("action")
        target_id = data.get("target")
        now = time.time()

        if now < player.cooldown_until:
            await ws.send(json.dumps({"type": "error", "message": "Cooldown!"}))
            return

        if target_id not in self.grid: return
        node = self.grid[target_id]
        p_stats = CLASSES[player.p_class]

        if action == "ATTACK":
            if node.owner == player.id:
                await ws.send(json.dumps({"type": "error", "message": "Nie atakuj swoich!"}))
                return

            player.cooldown_until = now + p_stats["cd"]
            await ws.send(json.dumps({"type": "cooldown", "duration": p_stats["cd"]}))

            async with node.lock:
                if node.owner and node.owner != player.id: node.is_infecting = False
                damage = random.randint(p_stats["dmg"][0], p_stats["dmg"][1])
                node.defense -= damage

                if node.defense <= 0:
                    node.owner = player.id
                    node.defense = 100
                    node.is_infecting = True
                    await self.broadcast({"type": "event", "message": f"🔥 {player.name} przejął {target_id}!"})
                else:
                    await self.broadcast({"type": "event", "message": f"⚔️ {player.name} atakuje {target_id} (-{damage}HP)."})

            await self.check_win_condition()

        elif action == "HEAL":
            if node.owner != player.id:
                await ws.send(json.dumps({"type": "error", "message": "Leczyć możesz tylko swoje węzły!"}))
                return
            
            player.cooldown_until = now + p_stats["cd"]
            await ws.send(json.dumps({"type": "cooldown", "duration": p_stats["cd"]}))

            async with node.lock:
                heal_amt = random.randint(15, 30)
                node.defense = min(150, node.defense + heal_amt)
                await self.broadcast({"type": "event", "message": f"🛡️ {player.name} wzmacnia {target_id} (+{heal_amt}HP)."})

        await self.send_state()

    async def handle_client(self, websocket):
        p_id = f"P-{str(uuid.uuid4())[:4]}"
        player = Player(p_id)
        self.clients[websocket] = player
        
        await websocket.send(json.dumps({"type": "welcome", "player_id": p_id, "classes": CLASSES}))
        await self.send_state()

        try:
            async for message in websocket:
                data = json.loads(message)
                action = data.get("action")

                if action in ["ATTACK", "HEAL"]:
                    await self.handle_action(player, data, websocket)
                elif action == "SET_NAME" and not player.name_set:
                    player.name = data.get("name", "")[:10]
                    player.name_set = True
                    await self.send_state()
                elif action == "SET_CLASS" and not player.class_set:
                    new_class = data.get("class", "").lower()
                    if new_class in CLASSES:
                        player.p_class = new_class
                        player.class_set = True
                        await self.send_state()
                elif action == "SET_COLOR" and not player.color_set:
                    new_color = data.get("color", "").lower()
                    if new_color in ALLOWED_COLORS:
                        player.color = new_color
                        player.color_set = True
                        await self.send_state()

        except ConnectionClosed: pass
        finally:
            del self.clients[websocket]
            await self.send_state()

async def main():
    server = CyberGridServer()
    async with websockets.serve(server.handle_client, "0.0.0.0", 8765):
        logging.info("Serwer uruchomiony na porcie 8765...")
        await asyncio.Future()

if __name__ == "__main__":
    asyncio.run(main())
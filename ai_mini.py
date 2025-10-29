"""
Campus Navigation System (Tkinter + A* + Map Image)
---------------------------------------------------
Fixed version:
- Dropdowns always visible at top
- Scrollable canvas for large map
- Minimize/Maximize supported
"""

import tkinter as tk
from tkinter import ttk, messagebox
from math import sqrt
from PIL import Image, ImageTk
import heapq
import os

# ---------- CONFIG ----------
MAP_PATH = "map.jpg"

# ---------- Define Nodes & Edges ----------
NODES = {
    "Entrance": (500, 1170),
    "Rajalakshmi School of Business": (380, 950),
    "Steve Jobs": (330, 530),
    "A Block": (540, 950),
    "B Block": (430, 750),
    "C Block": (620, 700),
    "Canteen": (540, 485),
    "Ground": (300, 300)
}


EDGES = {
    "Entrance": ["A Block", "Rajalakshmi School of Business"],
    "Rajalakshmi School of Business": ["Entrance", "Steve Jobs", "A Block"],
    "Steve Jobs": ["Rajalakshmi School of Business", "B Block"],
    "A Block": ["Entrance", "Rajalakshmi School of Business", "B Block", "C Block"],
    "B Block": ["Steve Jobs", "A Block", "C Block", "Canteen"],
    "C Block": ["A Block", "B Block", "Canteen"],
    "Canteen": ["C Block", "B Block", "Ground"],
    "Ground": ["Canteen", "Steve Jobs"]
}

# ---------- Utility Functions ----------
def euclidean(a, b):
    ax, ay = a
    bx, by = b
    return sqrt((ax - bx) ** 2 + (ay - by) ** 2)

def build_weighted_graph(nodes, edges):
    graph = {}
    for node in nodes:
        graph[node] = {}
    for n, neighs in edges.items():
        for v in neighs:
            dist = euclidean(nodes[n], nodes[v])
            graph[n][v] = dist
            graph[v][n] = dist
    return graph

GRAPH = build_weighted_graph(NODES, EDGES)

# ---------- A* Search ----------
def a_star(start, goal, graph, coords):
    def h(n):
        return euclidean(coords[n], coords[goal])

    open_heap = []
    heapq.heappush(open_heap, (h(start), 0.0, start))
    came_from = {}
    g_score = {n: float("inf") for n in graph}
    g_score[start] = 0.0
    closed = set()

    while open_heap:
        f, g, current = heapq.heappop(open_heap)
        if current in closed:
            continue
        closed.add(current)

        if current == goal:
            path = [current]
            while current in came_from:
                current = came_from[current]
                path.append(current)
            path.reverse()
            return path, g_score[goal]

        for neighbor, cost in graph[current].items():
            tentative_g = g_score[current] + cost
            if tentative_g < g_score[neighbor]:
                g_score[neighbor] = tentative_g
                came_from[neighbor] = current
                heapq.heappush(open_heap, (tentative_g + h(neighbor), tentative_g, neighbor))

    return None, float("inf")

# ---------- Tkinter GUI ----------
class CampusNavigatorApp:
    NODE_RADIUS = 8
    PATH_WIDTH = 4
    NODE_COLOR = "#1f77b4"
    NODE_LABEL_COLOR = "#000000"
    PATH_COLOR = "#ff5722"
    EDGE_COLOR = "#2f9a7a"

    def __init__(self, master):
        self.master = master
        master.title("Campus Navigation System - A* Path Finder")
        master.state("zoomed")  # start maximized
        self.master.minsize(750, 550)


        # ---------- Top Frame for Controls ----------
        control_frame = ttk.Frame(master)
        control_frame.pack(side="top", fill="x", padx=12, pady=(10, 6))

        ttk.Label(control_frame, text="Start:", font=("Arial", 11, "bold")).grid(row=0, column=0, padx=5)
        self.start_var = tk.StringVar(value=list(NODES.keys())[0])
        self.start_menu = ttk.Combobox(control_frame, textvariable=self.start_var,
                                       values=list(NODES.keys()), state="readonly", width=25)
        self.start_menu.grid(row=0, column=1, padx=5)

        ttk.Label(control_frame, text="Destination:", font=("Arial", 11, "bold")).grid(row=0, column=2, padx=5)
        self.goal_var = tk.StringVar(value=list(NODES.keys())[1])
        self.goal_menu = ttk.Combobox(control_frame, textvariable=self.goal_var,
                                      values=list(NODES.keys()), state="readonly", width=25)
        self.goal_menu.grid(row=0, column=3, padx=5)

        ttk.Button(control_frame, text="Find Path", command=self.find_path).grid(row=0, column=4, padx=8)
        ttk.Button(control_frame, text="Reset", command=self.reset_canvas).grid(row=0, column=5, padx=8)

        self.info_var = tk.StringVar(value="Select start and destination, then click 'Find Path'")
        ttk.Label(control_frame, textvariable=self.info_var, font=("Arial", 10)).grid(row=1, column=0, columnspan=6, pady=(6, 0))

        # ---------- Scrollable Canvas ----------
        canvas_container = ttk.Frame(master)
        canvas_container.pack(fill="both", expand=True)

        self.canvas = tk.Canvas(canvas_container, bg="white")
        self.canvas.pack(side="left", fill="both", expand=True)

        scrollbar_y = ttk.Scrollbar(canvas_container, orient="vertical", command=self.canvas.yview)
        scrollbar_y.pack(side="right", fill="y")
        scrollbar_x = ttk.Scrollbar(master, orient="horizontal", command=self.canvas.xview)
        scrollbar_x.pack(side="bottom", fill="x")

        self.canvas.configure(xscrollcommand=scrollbar_x.set, yscrollcommand=scrollbar_y.set)

        # ---------- Load Image ----------
        if not os.path.exists(MAP_PATH):
            messagebox.showerror("Image not found",
                                 f"Map image not found at:\n{MAP_PATH}")
            master.destroy()
            return

        self.raw_image = Image.open(MAP_PATH).convert("RGBA")

# Reduce image size more to fit on screen comfortably

# 🔧 Always shrink image by a fixed ratio (e.g., 0.6 = 60% smaller)
        scale_ratio = 0.6
        new_size = (int(self.raw_image.width * scale_ratio),
                    int(self.raw_image.height * scale_ratio))

        self.map_image = self.raw_image.resize(new_size, Image.LANCZOS)
        self.scale_factor = scale_ratio  # used for adjusting node coords



        # Resize for better fit
        

        x_offset = -25
        self.coords = {n: (int(x * self.scale_factor) + x_offset,
                           int(y * self.scale_factor)) for n, (x, y) in NODES.items()}

        self.tk_map = ImageTk.PhotoImage(self.map_image)
        self.map_item = self.canvas.create_image(0, 0, image=self.tk_map, anchor="nw")

        self.draw_graph_edges()
        self.draw_nodes_labels()
        self.drawn_items = []

    # ---------- Drawing ----------
    def draw_graph_edges(self):
        for n, neighs in GRAPH.items():
            x1, y1 = self.coords[n]
            for nb in neighs:
                if n < nb:
                    x2, y2 = self.coords[nb]
                    self.canvas.create_line(x1, y1, x2, y2, fill=self.EDGE_COLOR, width=2, dash=(3, 6))

    def draw_nodes_labels(self):
        for n, (x, y) in self.coords.items():
            r = self.NODE_RADIUS
            self.canvas.create_oval(x - r, y - r, x + r, y + r, fill=self.NODE_COLOR, outline="")
            #self.canvas.create_text(x, y - r - 8, text=n, fill=self.NODE_LABEL_COLOR,
                                    #font=("Arial", 9, "bold"), anchor="s")

    # ---------- Actions ----------
    def reset_canvas(self):
        for item in self.drawn_items:
            self.canvas.delete(item)
        self.drawn_items.clear()
        self.info_var.set("Select start and destination, then click 'Find Path'")

    def find_path(self):
        start = self.start_var.get()
        goal = self.goal_var.get()

        if start == goal:
            messagebox.showinfo("Same location", "Start and destination are the same.")
            return

        path, distance = a_star(start, goal, GRAPH, NODES)
        if path is None:
            messagebox.showwarning("No path", "No path could be found between the chosen locations.")
            return

        self.reset_canvas()
        path_coords = [self.coords[n] for n in path]

        for i in range(len(path_coords) - 1):
            x1, y1 = path_coords[i]
            x2, y2 = path_coords[i + 1]
            line = self.canvas.create_line(x1, y1, x2, y2,
                                           fill=self.PATH_COLOR, width=self.PATH_WIDTH, capstyle=tk.ROUND)
            self.drawn_items.append(line)

        for n in path:
            x, y = self.coords[n]
            r = self.NODE_RADIUS + 2
            circ = self.canvas.create_oval(x - r, y - r, x + r, y + r, fill=self.PATH_COLOR, outline="")
            self.drawn_items.append(circ)

        dist_str = f"{distance:.1f} units (approx)"
        self.info_var.set(f"Path: {' → '.join(path)} | Total Distance: {dist_str}")

# ---------- Run ----------
def main():
    root = tk.Tk()
    app = CampusNavigatorApp(root)
    root.mainloop()

if __name__ == "__main__":
    main()

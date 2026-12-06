import json
import re
import subprocess
import threading
import tkinter as tk
from pathlib import Path
from tkinter import messagebox, ttk

RAIZ = Path(__file__).resolve().parent

# Configura aquí cada sección: clave, título de pestaña, ruta del archivo JS y variable global JS
CATALOGOS = {
    "helados": {
        "titulo": "Helados",
        "ruta": RAIZ / "helados" / "catalogo_helados.js",
        "prefijo_js": "window.CATALOGO_HELADOS = ",
    },
    "comida": {
        "titulo": "Comida",
        "ruta": RAIZ / "comidas" / "catalogo_comidas.js",
        "prefijo_js": "window.CATALOGO_COMIDAS = ",
    },
    # Futuro ejemplo:
    # "bebidas": {
    #     "titulo": "Bebidas",
    #     "ruta": RAIZ / "bebidas" / "catalogo_bebidas.js",
    #     "prefijo_js": "window.CATALOGO_BEBIDAS = ",
    # },
    # "chucherias": {
    #     "titulo": "Chucherías",
    #     "ruta": RAIZ / "chucherias" / "catalogo_chucherias.js",
    #     "prefijo_js": "window.CATALOGO_CHUCHERIAS = ",
    # },
}


def cargar_catalogo(ruta: Path, prefijo_js: str):
    if not ruta.exists():
        return []
    texto = ruta.read_text(encoding="utf-8").strip()
    if not texto:
        return []

    inicio = texto.find("[")
    if inicio == -1:
        return []

    nivel = 0
    en_string = False
    escape = False
    fin = -1

    for i in range(inicio, len(texto)):
        ch = texto[i]
        if en_string:
            if escape:
                escape = False
            elif ch == "\\":
                escape = True
            elif ch == '"':
                en_string = False
        else:
            if ch == '"':
                en_string = True
            elif ch == "[":
                nivel += 1
            elif ch == "]":
                nivel -= 1
                if nivel == 0:
                    fin = i
                    break

    if fin == -1:
        return []

    bloque_array = texto[inicio : fin + 1]

    lineas_limpias = []
    for linea in bloque_array.splitlines():
        sin_com = re.sub(r'(?<!:)//(?=(?:[^"]*"[^"]*")*[^"]*$).*', "", linea)
        if sin_com.strip():
            lineas_limpias.append(sin_com)
    bloque_limpio = "\n".join(lineas_limpias)

    try:
        datos = json.loads(bloque_limpio)
    except json.JSONDecodeError:
        texto_normalizado = re.sub(r'([{\[,]\s*)([A-Za-z0-9_]+)\s*:', r'\1"\2":', bloque_limpio)
        texto_normalizado = re.sub(r',\s*([}\]])', r'\1', texto_normalizado)
        datos = json.loads(texto_normalizado)

    return datos if isinstance(datos, list) else []


def guardar_catalogo(ruta: Path, prefijo_js: str, datos: list):
    ruta.parent.mkdir(parents=True, exist_ok=True)
    contenido = prefijo_js + json.dumps(datos, ensure_ascii=False, indent=4) + ";\n"
    ruta.write_text(contenido, encoding="utf-8")


class PestanaCatalogo:
    def __init__(self, parent, clave: str, config: dict, on_estado):
        self.clave = clave
        self.config = config
        self.on_estado = on_estado
        self.datos = []

        try:
            self.datos = cargar_catalogo(self.config["ruta"], self.config["prefijo_js"])
        except Exception as e:
            messagebox.showerror(f"Error al cargar {self.config['titulo']}", str(e))
            self.datos = []

        self._construir_ui(parent)
        self._refrescar_tabla()

    def guardar(self):
        guardar_catalogo(self.config["ruta"], self.config["prefijo_js"], self.datos)

    def _construir_ui(self, parent):
        contenedor = ttk.Frame(parent, padding=12)
        contenedor.pack(fill="both", expand=True)

        ttk.Label(
            contenedor,
            text=f"{self.config['titulo']} — Precios base y Stock",
            font=("Segoe UI", 13, "bold"),
        ).pack(anchor="w", pady=(0, 8))

        cuerpo = ttk.Frame(contenedor)
        cuerpo.pack(fill="both", expand=True)

        columnas = ("nombre", "precio", "stock")
        self.tree = ttk.Treeview(cuerpo, columns=columnas, show="headings", height=12)
        self.tree.heading("nombre", text="Producto")
        self.tree.heading("precio", text="Precio base")
        self.tree.heading("stock", text="Estado")

        self.tree.column("nombre", width=310, anchor="w")
        self.tree.column("precio", width=110, anchor="e")
        self.tree.column("stock", width=140, anchor="center")

        scrollbar = ttk.Scrollbar(cuerpo, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scrollbar.set)

        self.tree.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="left", fill="y", padx=(0, 12))
        self.tree.bind("<<TreeviewSelect>>", self._al_seleccionar)

        panel = ttk.LabelFrame(cuerpo, text="Acciones", padding=12)
        panel.pack(side="right", fill="y")

        ttk.Label(panel, text="Seleccionado:", font=("Segoe UI", 9, "bold")).pack(anchor="w")
        self.lbl_seleccion = ttk.Label(panel, text="Ninguno", wraplength=180)
        self.lbl_seleccion.pack(anchor="w", pady=(2, 12))

        ttk.Label(panel, text="Precio base (€):").pack(anchor="w")
        self.entry_precio = ttk.Entry(panel, width=16)
        self.entry_precio.pack(anchor="w", pady=(4, 6))
        self.entry_precio.bind("<Return>", lambda _e: self._guardar_precio())

        ttk.Button(panel, text="Guardar precio", command=self._guardar_precio).pack(fill="x", pady=(0, 14))
        ttk.Button(panel, text="Alternar SIN STOCK", command=self._alternar_stock).pack(fill="x", pady=(0, 12))

        if not self.config["ruta"].exists():
            ttk.Label(
                panel,
                text=f"Nota: aún no existe\n{self.config['ruta'].name}\n(se creará al guardar).",
                font=("Segoe UI", 8),
                foreground="#666666",
                wraplength=180,
            ).pack(anchor="w", pady=(8, 0))

    def _refrescar_tabla(self, indice_a_mantener=None):
        for fila in self.tree.get_children():
            self.tree.delete(fila)

        for i, item in enumerate(self.datos):
            precio = f"{float(item.get('precio', 0)):.2f} €"
            estado = "SIN STOCK" if item.get("sinStock") else "DISPONIBLE"
            self.tree.insert("", "end", iid=str(i), values=(item.get("nombre", ""), precio, estado))

        if indice_a_mantener is not None and 0 <= indice_a_mantener < len(self.datos):
            iid = str(indice_a_mantener)
            self.tree.selection_set(iid)
            self.tree.focus(iid)
            self._cargar_campos_de_indice(indice_a_mantener)

    def _obtener_indice_seleccionado(self):
        sel = self.tree.selection()
        if not sel:
            return None
        return int(sel[0])

    def _cargar_campos_de_indice(self, idx):
        item = self.datos[idx]
        self.lbl_seleccion.config(text=item.get("nombre", ""))
        self.entry_precio.delete(0, tk.END)
        self.entry_precio.insert(0, f"{float(item.get('precio', 0)):.2f}")

    def _al_seleccionar(self, _event):
        idx = self._obtener_indice_seleccionado()
        if idx is not None:
            self._cargar_campos_de_indice(idx)

    def _guardar_precio(self):
        idx = self._obtener_indice_seleccionado()
        if idx is None:
            messagebox.showwarning("Aviso", "Selecciona primero un elemento de la lista.")
            return

        texto_precio = self.entry_precio.get().strip().replace(",", ".")
        try:
            nuevo_precio = round(float(texto_precio), 2)
            if nuevo_precio < 0:
                raise ValueError()
        except ValueError:
            messagebox.showerror("Precio no válido", "Escribe un número válido (por ejemplo 2.50).")
            return

        self.datos[idx]["precio"] = nuevo_precio
        self.guardar()
        self._refrescar_tabla(indice_a_mantener=idx)
        self.on_estado(
            f"[{self.config['titulo']}] Precio base actualizado: {self.datos[idx]['nombre']} -> {nuevo_precio:.2f} €"
        )

    def _alternar_stock(self):
        idx = self._obtener_indice_seleccionado()
        if idx is None:
            messagebox.showwarning("Aviso", "Selecciona primero un elemento de la lista.")
            return

        actual = bool(self.datos[idx].get("sinStock"))
        self.datos[idx]["sinStock"] = not actual
        self.guardar()
        self._refrescar_tabla(indice_a_mantener=idx)

        estado_txt = "SIN STOCK" if self.datos[idx]["sinStock"] else "DISPONIBLE"
        self.on_estado(f"[{self.config['titulo']}] {self.datos[idx]['nombre']} marcado como {estado_txt}.")


class GestorMenuApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Gestor de Carta — Precios y Stock")
        self.root.geometry("740x560")
        self.root.minsize(620, 460)
        self.pestanas = {}

        self._construir_interfaz()

    def _construir_interfaz(self):
        self.lbl_estado = ttk.Label(self.root, text="Listo.", padding=(14, 6), foreground="#444444")
        self.lbl_estado.pack(fill="x", side="bottom")

        barra_git = ttk.LabelFrame(self.root, text="Sincronización GitHub", padding=(12, 8))
        barra_git.pack(fill="x", side="bottom", padx=12, pady=(0, 8))

        ttk.Label(barra_git, text="Mensaje:").pack(side="left", padx=(0, 6))
        self.entry_commit = ttk.Entry(barra_git, width=28)
        self.entry_commit.insert(0, "Actualizar carta")
        self.entry_commit.pack(side="left", padx=(0, 10))
        self.entry_commit.bind("<Return>", lambda _e: self._subir_github())

        self.btn_git = ttk.Button(barra_git, text="Subir a GitHub", command=self._subir_github)
        self.btn_git.pack(side="right")

        notebook = ttk.Notebook(self.root)
        notebook.pack(fill="both", expand=True, padx=12, pady=(10, 6))

        for clave, cfg in CATALOGOS.items():
            frame_tab = ttk.Frame(notebook)
            notebook.add(frame_tab, text=cfg["titulo"])
            self.pestanas[clave] = PestanaCatalogo(frame_tab, clave, cfg, self._poner_estado)

    def _poner_estado(self, texto: str):
        self.lbl_estado.config(text=texto)

    def _subir_github(self):
        for pestana in self.pestanas.values():
            pestana.guardar()

        mensaje = self.entry_commit.get().strip() or "Actualizar carta"
        self.btn_git.config(state="disabled")
        self._poner_estado("Sincronizando y subiendo a GitHub...")

        creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)

        def correr_git(args):
            return subprocess.run(
                ["git", *args],
                cwd=RAIZ,
                check=True,
                capture_output=True,
                text=True,
                creationflags=creationflags,
            )

        def tarea():
            try:
                correr_git(["add", "."])

                hay_cambios = subprocess.run(
                    ["git", "diff", "--cached", "--quiet"],
                    cwd=RAIZ,
                    creationflags=creationflags,
                ).returncode != 0

                if hay_cambios:
                    correr_git(["commit", "-m", mensaje])

                correr_git(["pull", "--rebase", "--autostash", "origin", "main"])
                correr_git(["push", "-u", "origin", "main"])
                self.root.after(0, lambda: self._fin_git(True, "Subido a GitHub correctamente."))
            except subprocess.CalledProcessError as e:
                detalle = (e.stderr or e.stdout or str(e)).strip()
                if "nothing to commit" in detalle.lower():
                    try:
                        correr_git(["pull", "--rebase", "--autostash", "origin", "main"])
                        correr_git(["push", "-u", "origin", "main"])
                        self.root.after(0, lambda: self._fin_git(True, "Todo al día y sincronizado con GitHub."))
                        return
                    except subprocess.CalledProcessError as e2:
                        detalle = (e2.stderr or e2.stdout or str(e2)).strip()
                self.root.after(0, lambda: self._fin_git(False, detalle))

        threading.Thread(target=tarea, daemon=True).start()

    def _fin_git(self, ok, mensaje):
        self.btn_git.config(state="normal")
        if ok:
            self._poner_estado(mensaje)
            messagebox.showinfo("GitHub", mensaje)
        else:
            self._poner_estado("Error al subir a GitHub.")
            messagebox.showerror("Error de Git", mensaje)


def main():
    root = tk.Tk()
    GestorMenuApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
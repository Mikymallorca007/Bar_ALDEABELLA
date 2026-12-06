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


def _obtener_extras_articulo(item: dict) -> list:
    extras = item.get("ingredientes")
    return extras if isinstance(extras, list) else []


def _es_articulo_con_extras(item: dict) -> bool:
    return len(_obtener_extras_articulo(item)) > 0


def _formatear_precio_extras(item: dict) -> str:
    extras = _obtener_extras_articulo(item)
    precios = [
        float(ing.get("precio", 0))
        for ing in extras
        if not ing.get("sinStock")
    ]
    positivos = [p for p in precios if p > 0]
    if positivos:
        return f"Desde {min(positivos):.2f} €"
    return "Según extras"


class PestanaCatalogo:
    def __init__(self, parent, clave: str, config: dict, on_estado):
        self.clave = clave
        self.config = config
        self.on_estado = on_estado
        self.datos = []
        self.indices_fijos = []
        self.indices_extras = []

        try:
            self.datos = cargar_catalogo(self.config["ruta"], self.config["prefijo_js"])
        except Exception as e:
            messagebox.showerror(f"Error al cargar {self.config['titulo']}", str(e))
            self.datos = []

        self._construir_ui(parent)
        self._refrescar_tablas()

    def guardar(self):
        guardar_catalogo(self.config["ruta"], self.config["prefijo_js"], self.datos)

    def _construir_ui(self, parent):
        contenedor = ttk.Frame(parent, padding=10)
        contenedor.pack(fill="both", expand=True)

        ttk.Label(
            contenedor,
            text=f"{self.config['titulo']} — Precios y Stock",
            font=("Segoe UI", 13, "bold"),
        ).pack(anchor="w", pady=(0, 6))

        cuerpo = ttk.Frame(contenedor)
        cuerpo.pack(fill="both", expand=True)

        izquierda = ttk.Frame(cuerpo)
        izquierda.pack(side="left", fill="both", expand=True, padx=(0, 10))

        # Apartado superior: Artículos de precio fijo
        marco_fijos = ttk.LabelFrame(izquierda, text="Precio fijo", padding=6)
        marco_fijos.pack(fill="both", expand=True, pady=(0, 8))

        cols_fijos = ("nombre", "precio", "stock")
        self.tree_fijos = ttk.Treeview(marco_fijos, columns=cols_fijos, show="headings", height=8)
        self.tree_fijos.heading("nombre", text="Producto")
        self.tree_fijos.heading("precio", text="Precio")
        self.tree_fijos.heading("stock", text="Estado")

        self.tree_fijos.column("nombre", width=260, anchor="w")
        self.tree_fijos.column("precio", width=95, anchor="e")
        self.tree_fijos.column("stock", width=115, anchor="center")

        scroll_fijos = ttk.Scrollbar(marco_fijos, orient="vertical", command=self.tree_fijos.yview)
        self.tree_fijos.configure(yscrollcommand=scroll_fijos.set)
        self.tree_fijos.pack(side="left", fill="both", expand=True)
        scroll_fijos.pack(side="right", fill="y")
        self.tree_fijos.bind("<<TreeviewSelect>>", self._al_seleccionar_fijo)

        # Apartado inferior: Artículos con precios por ingredientes / extras
        marco_extras = ttk.LabelFrame(izquierda, text="Artículos con ingredientes / extras", padding=6)
        marco_extras.pack(fill="both", expand=True)

        cols_extras = ("nombre", "desde", "stock")
        self.tree_extras = ttk.Treeview(marco_extras, columns=cols_extras, show="headings", height=6)
        self.tree_extras.heading("nombre", text="Producto")
        self.tree_extras.heading("desde", text="Referencia")
        self.tree_extras.heading("stock", text="Estado")

        self.tree_extras.column("nombre", width=260, anchor="w")
        self.tree_extras.column("desde", width=115, anchor="e")
        self.tree_extras.column("stock", width=115, anchor="center")

        scroll_extras = ttk.Scrollbar(marco_extras, orient="vertical", command=self.tree_extras.yview)
        self.tree_extras.configure(yscrollcommand=scroll_extras.set)
        self.tree_extras.pack(side="left", fill="both", expand=True)
        scroll_extras.pack(side="right", fill="y")
        self.tree_extras.bind("<<TreeviewSelect>>", self._al_seleccionar_extra)

        # Panel lateral de acciones
        panel = ttk.LabelFrame(cuerpo, text="Acciones", padding=10)
        panel.pack(side="right", fill="y")

        ttk.Label(panel, text="Seleccionado:", font=("Segoe UI", 9, "bold")).pack(anchor="w")
        self.lbl_seleccion = ttk.Label(panel, text="Ninguno", wraplength=190)
        self.lbl_seleccion.pack(anchor="w", pady=(2, 4))

        self.lbl_tipo = ttk.Label(panel, text="", font=("Segoe UI", 8), foreground="#666666", wraplength=190)
        self.lbl_tipo.pack(anchor="w", pady=(0, 10))

        self.lbl_precio_titulo = ttk.Label(panel, text="Nuevo precio (€):")
        self.lbl_precio_titulo.pack(anchor="w")
        self.entry_precio = ttk.Entry(panel, width=16)
        self.entry_precio.pack(anchor="w", pady=(4, 6))
        self.entry_precio.bind("<Return>", lambda _e: self._guardar_precio())

        self.btn_guardar_precio = ttk.Button(panel, text="Guardar precio", command=self._guardar_precio)
        self.btn_guardar_precio.pack(fill="x", pady=(0, 12))

        ttk.Button(panel, text="Alternar SIN STOCK", command=self._alternar_stock).pack(fill="x", pady=(0, 10))

        # Muestra SOLO los ingredientes / extras asignados al artículo seleccionado arriba
        self.marco_ing = ttk.LabelFrame(panel, text="Ingredientes / Extras del artículo", padding=8)
        self.marco_ing.pack(fill="both", expand=True, pady=(4, 0))

        self.combo_ing = ttk.Combobox(self.marco_ing, state="disabled", width=18)
        self.combo_ing.pack(fill="x", pady=(0, 6))
        self.combo_ing.bind("<<ComboboxSelected>>", self._al_seleccionar_ingrediente)

        ttk.Label(self.marco_ing, text="Precio extra (€):").pack(anchor="w")
        self.entry_precio_ing = ttk.Entry(self.marco_ing, width=14)
        self.entry_precio_ing.pack(anchor="w", pady=(2, 6))
        self.entry_precio_ing.bind("<Return>", lambda _e: self._guardar_ingrediente())

        self.btn_guardar_ing = ttk.Button(self.marco_ing, text="Guardar extra", command=self._guardar_ingrediente)
        self.btn_guardar_ing.pack(fill="x", pady=(0, 4))

        self.btn_stock_ing = ttk.Button(self.marco_ing, text="Stock extra", command=self._alternar_stock_ingrediente)
        self.btn_stock_ing.pack(fill="x")

        if not self.config["ruta"].exists():
            ttk.Label(
                panel,
                text=f"Nota: aún no existe\n{self.config['ruta'].name}\n(se creará al guardar).",
                font=("Segoe UI", 8),
                foreground="#666666",
                wraplength=190,
            ).pack(anchor="w", pady=(8, 0))

        self._limpiar_panel_extras()

    def _limpiar_panel_extras(self):
        self.combo_ing.set("")
        self.combo_ing["values"] = []
        self.combo_ing.config(state="disabled")
        self.entry_precio_ing.delete(0, tk.END)
        self.entry_precio_ing.config(state="disabled")
        self.btn_guardar_ing.config(state="disabled")
        self.btn_stock_ing.config(state="disabled")

    def _cargar_extras_de_item(self, item: dict):
        extras = _obtener_extras_articulo(item)
        if not extras:
            self._limpiar_panel_extras()
            return

        self.combo_ing.config(state="readonly")
        self.entry_precio_ing.config(state="normal")
        self.btn_guardar_ing.config(state="normal")
        self.btn_stock_ing.config(state="normal")

        valores = [
            f"{ing.get('nombre', ing.get('id', 'Extra'))} — {float(ing.get('precio', 0)):.2f} €"
            + (" [SIN STOCK]" if ing.get("sinStock") else "")
            for ing in extras
        ]
        self.combo_ing["values"] = valores
        self.combo_ing.current(0)
        self._cargar_ingrediente_actual()

    def _refrescar_tablas(self, indice_a_mantener=None):
        for fila in self.tree_fijos.get_children():
            self.tree_fijos.delete(fila)
        for fila in self.tree_extras.get_children():
            self.tree_extras.delete(fila)

        self.indices_fijos = []
        self.indices_extras = []

        for i, item in enumerate(self.datos):
            estado = "SIN STOCK" if item.get("sinStock") else "DISPONIBLE"
            if _es_articulo_con_extras(item):
                self.indices_extras.append(i)
                ref = _formatear_precio_extras(item)
                self.tree_extras.insert("", "end", iid=str(i), values=(item.get("nombre", ""), ref, estado))
            else:
                self.indices_fijos.append(i)
                precio = f"{float(item.get('precio', 0)):.2f} €"
                self.tree_fijos.insert("", "end", iid=str(i), values=(item.get("nombre", ""), precio, estado))

        if indice_a_mantener is not None and 0 <= indice_a_mantener < len(self.datos):
            iid = str(indice_a_mantener)
            if _es_articulo_con_extras(self.datos[indice_a_mantener]):
                self.tree_extras.selection_set(iid)
                self.tree_extras.focus(iid)
            else:
                self.tree_fijos.selection_set(iid)
                self.tree_fijos.focus(iid)
            self._cargar_campos_de_indice(indice_a_mantener)

    def _obtener_indice_seleccionado(self):
        sel_f = self.tree_fijos.selection()
        if sel_f:
            return int(sel_f[0])
        sel_e = self.tree_extras.selection()
        if sel_e:
            return int(sel_e[0])
        return None

    def _cargar_campos_de_indice(self, idx):
        item = self.datos[idx]
        self.lbl_seleccion.config(text=item.get("nombre", ""))

        if _es_articulo_con_extras(item):
            self.lbl_tipo.config(text="Apartado: Ingredientes / extras")
            self.entry_precio.config(state="disabled")
            self.btn_guardar_precio.config(state="disabled")
            self.entry_precio.delete(0, tk.END)
            self.entry_precio.insert(0, _formatear_precio_extras(item))
        else:
            self.lbl_tipo.config(text="Apartado: Precio fijo")
            self.entry_precio.config(state="normal")
            self.btn_guardar_precio.config(state="normal")
            self.entry_precio.delete(0, tk.END)
            self.entry_precio.insert(0, f"{float(item.get('precio', 0)):.2f}")

        self._cargar_extras_de_item(item)

    def _al_seleccionar_fijo(self, _event):
        if self.tree_fijos.selection():
            self.tree_extras.selection_remove(*self.tree_extras.selection())
            idx = int(self.tree_fijos.selection()[0])
            self._cargar_campos_de_indice(idx)

    def _al_seleccionar_extra(self, _event):
        if self.tree_extras.selection():
            self.tree_fijos.selection_remove(*self.tree_fijos.selection())
            idx = int(self.tree_extras.selection()[0])
            self._cargar_campos_de_indice(idx)

    def _cargar_ingrediente_actual(self):
        idx = self._obtener_indice_seleccionado()
        if idx is None:
            self._limpiar_panel_extras()
            return
        extras = _obtener_extras_articulo(self.datos[idx])
        pos = self.combo_ing.current()
        if 0 <= pos < len(extras):
            ing = extras[pos]
            self.entry_precio_ing.config(state="normal")
            self.entry_precio_ing.delete(0, tk.END)
            self.entry_precio_ing.insert(0, f"{float(ing.get('precio', 0)):.2f}")
        else:
            self._limpiar_panel_extras()

    def _al_seleccionar_ingrediente(self, _event):
        self._cargar_ingrediente_actual()

    def _guardar_ingrediente(self):
        idx = self._obtener_indice_seleccionado()
        if idx is None:
            return
        extras = _obtener_extras_articulo(self.datos[idx])
        pos = self.combo_ing.current()
        if not (0 <= pos < len(extras)):
            return

        texto_precio = self.entry_precio_ing.get().strip().replace(",", ".")
        try:
            nuevo_precio = round(float(texto_precio), 2)
            if nuevo_precio < 0:
                raise ValueError()
        except ValueError:
            messagebox.showerror("Precio no válido", "Escribe un número válido para el extra (por ejemplo 2.40).")
            return

        extras[pos]["precio"] = nuevo_precio
        self.guardar()
        self._refrescar_tablas(indice_a_mantener=idx)
        self.combo_ing.current(pos)
        self._cargar_ingrediente_actual()
        self.on_estado(
            f"[{self.config['titulo']}] Extra actualizado en {self.datos[idx]['nombre']}: {nuevo_precio:.2f} €"
        )

    def _alternar_stock_ingrediente(self):
        idx = self._obtener_indice_seleccionado()
        if idx is None:
            return
        extras = _obtener_extras_articulo(self.datos[idx])
        pos = self.combo_ing.current()
        if not (0 <= pos < len(extras)):
            return

        actual = bool(extras[pos].get("sinStock"))
        extras[pos]["sinStock"] = not actual
        self.guardar()
        self._refrescar_tablas(indice_a_mantener=idx)
        self.combo_ing.current(pos)
        self._cargar_ingrediente_actual()
        estado_txt = "SIN STOCK" if extras[pos]["sinStock"] else "DISPONIBLE"
        self.on_estado(
            f"[{self.config['titulo']}] Extra {extras[pos].get('nombre', '')} -> {estado_txt}."
        )

    def _guardar_precio(self):
        idx = self._obtener_indice_seleccionado()
        if idx is None:
            messagebox.showwarning("Aviso", "Selecciona primero un elemento de la lista.")
            return

        if _es_articulo_con_extras(self.datos[idx]):
            messagebox.showinfo("Artículo con extras", "Este artículo calcula su precio desde sus ingredientes/extras.")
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
        self._refrescar_tablas(indice_a_mantener=idx)
        self.on_estado(f"[{self.config['titulo']}] Precio actualizado: {self.datos[idx]['nombre']} -> {nuevo_precio:.2f} €")

    def _alternar_stock(self):
        idx = self._obtener_indice_seleccionado()
        if idx is None:
            messagebox.showwarning("Aviso", "Selecciona primero un elemento de la lista.")
            return

        actual = bool(self.datos[idx].get("sinStock"))
        self.datos[idx]["sinStock"] = not actual
        self.guardar()
        self._refrescar_tablas(indice_a_mantener=idx)

        estado_txt = "SIN STOCK" if self.datos[idx]["sinStock"] else "DISPONIBLE"
        self.on_estado(f"[{self.config['titulo']}] {self.datos[idx]['nombre']} marcado como {estado_txt}.")


class GestorMenuApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Gestor de Carta — Precios y Stock")
        self.root.geometry("820x620")
        self.root.minsize(680, 500)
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
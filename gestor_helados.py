import json
import re
import subprocess
import threading
import tkinter as tk
from pathlib import Path
from tkinter import messagebox, ttk

RAIZ = Path(__file__).resolve().parent
CATALOGO_PATH = RAIZ / "helados" / "catalogo_helados.js"
PREFIJO_JS = "window.CATALOGO_HELADOS = "


def cargar_catalogo():
    if not CATALOGO_PATH.exists():
        raise FileNotFoundError(f"No se encuentra {CATALOGO_PATH}")
    texto = CATALOGO_PATH.read_text(encoding="utf-8").strip()
    if texto.startswith(PREFIJO_JS):
        texto = texto[len(PREFIJO_JS):]
    texto = re.sub(r";\s*$", "", texto).strip()

    try:
        return json.loads(texto)
    except json.JSONDecodeError:
        texto_normalizado = re.sub(r'([{\[,]\s*)([A-Za-z0-9_]+)\s*:', r'\1"\2":', texto)
        texto_normalizado = re.sub(r',\s*([}\]])', r'\1', texto_normalizado)
        return json.loads(texto_normalizado)


def guardar_catalogo(datos):
    contenido = PREFIJO_JS + json.dumps(datos, ensure_ascii=False, indent=4) + ";\n"
    CATALOGO_PATH.write_text(contenido, encoding="utf-8")


class GestorHeladosApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Gestor de Helados - Precios y Stock")
        self.root.geometry("680x500")
        self.root.minsize(560, 420)

        try:
            self.datos = cargar_catalogo()
        except Exception as e:
            messagebox.showerror("Error al cargar catálogo", str(e))
            self.datos = []

        self._construir_interfaz()
        self._refrescar_tabla()

    def _construir_interfaz(self):
        main_frame = ttk.Frame(self.root, padding=14)
        main_frame.pack(fill="both", expand=True)

        ttk.Label(
            main_frame,
            text="Helados — Precios y Stock",
            font=("Segoe UI", 14, "bold")
        ).pack(anchor="w", pady=(0, 8))

        # Tabla de helados
        columnas = ("nombre", "precio", "stock")
        self.tree = ttk.Treeview(main_frame, columns=columnas, show="headings", height=12)
        self.tree.heading("nombre", text="Helado")
        self.tree.heading("precio", text="Precio")
        self.tree.heading("stock", text="Estado")

        self.tree.column("nombre", width=310, anchor="w")
        self.tree.column("precio", width=110, anchor="e")
        self.tree.column("stock", width=140, anchor="center")

        scrollbar = ttk.Scrollbar(main_frame, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scrollbar.set)

        self.tree.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="left", fill="y", padx=(0, 12))
        self.tree.bind("<<TreeviewSelect>>", self._al_seleccionar)

        # Panel lateral derecho de acciones
        panel = ttk.LabelFrame(main_frame, text="Acciones", padding=12)
        panel.pack(side="right", fill="y")

        ttk.Label(panel, text="Seleccionado:", font=("Segoe UI", 9, "bold")).pack(anchor="w")
        self.lbl_seleccion = ttk.Label(panel, text="Ninguno", wraplength=180)
        self.lbl_seleccion.pack(anchor="w", pady=(2, 12))

        ttk.Label(panel, text="Nuevo precio (€):").pack(anchor="w")
        self.entry_precio = ttk.Entry(panel, width=16)
        self.entry_precio.pack(anchor="w", pady=(4, 6))

        ttk.Button(panel, text="Guardar precio", command=self._guardar_precio).pack(fill="x", pady=(0, 14))

        ttk.Button(panel, text="Alternar SIN STOCK", command=self._alternar_stock).pack(fill="x", pady=(0, 18))

        ttk.Separator(panel, orient="horizontal").pack(fill="x", pady=(4, 12))

        ttk.Label(panel, text="Mensaje GitHub:").pack(anchor="w")
        self.entry_commit = ttk.Entry(panel, width=22)
        self.entry_commit.insert(0, "Actualizar helados")
        self.entry_commit.pack(anchor="w", pady=(4, 8))

        self.btn_git = ttk.Button(panel, text="Subir a GitHub", command=self._subir_github)
        self.btn_git.pack(fill="x")

        self.lbl_estado = ttk.Label(self.root, text="Listo.", padding=(14, 6), foreground="#444444")
        self.lbl_estado.pack(fill="x", side="bottom")

    def _refrescar_tabla(self, indice_a_mantener=None):
        for fila in self.tree.get_children():
            self.tree.delete(fila)

        for i, item in enumerate(self.datos):
            precio = f"{float(item.get('precio', 0)):.2f} €"
            estado = "SIN STOCK" if item.get("sinStock") else "DISPONIBLE"
            self.tree.insert("", "end", iid=str(i), values=(item["nombre"], precio, estado))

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
        self.lbl_seleccion.config(text=item["nombre"])
        self.entry_precio.delete(0, tk.END)
        self.entry_precio.insert(0, f"{float(item.get('precio', 0)):.2f}")

    def _al_seleccionar(self, _event):
        idx = self._obtener_indice_seleccionado()
        if idx is not None:
            self._cargar_campos_de_indice(idx)

    def _guardar_precio(self):
        idx = self._obtener_indice_seleccionado()
        if idx is None:
            messagebox.showwarning("Aviso", "Selecciona primero un helado de la lista.")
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
        guardar_catalogo(self.datos)
        self._refrescar_tabla(indice_a_mantener=idx)
        self.lbl_estado.config(text=f"Precio actualizado: {self.datos[idx]['nombre']} -> {nuevo_precio:.2f} €")

    def _alternar_stock(self):
        idx = self._obtener_indice_seleccionado()
        if idx is None:
            messagebox.showwarning("Aviso", "Selecciona primero un helado de la lista.")
            return

        actual = bool(self.datos[idx].get("sinStock"))
        self.datos[idx]["sinStock"] = not actual
        guardar_catalogo(self.datos)
        self._refrescar_tabla(indice_a_mantener=idx)

        estado_txt = "SIN STOCK" if self.datos[idx]["sinStock"] else "DISPONIBLE"
        self.lbl_estado.config(text=f"{self.datos[idx]['nombre']} marcado como {estado_txt}.")

    def _subir_github(self):
        guardar_catalogo(self.datos)
        mensaje = self.entry_commit.get().strip() or "Actualizar helados"
        self.btn_git.config(state="disabled")
        self.lbl_estado.config(text="Sincronizando y subiendo a GitHub...")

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
            self.lbl_estado.config(text=mensaje)
            messagebox.showinfo("GitHub", mensaje)
        else:
            self.lbl_estado.config(text="Error al subir a GitHub.")
            messagebox.showerror("Error de Git", mensaje)


def main():
    root = tk.Tk()
    GestorHeladosApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()

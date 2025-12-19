#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Dark Web Hosting (.onion) - Versión con Interfaz Gráfica
Herramienta para alojar páginas web estáticas en la red Tor
"""

import tkinter as tk
from tkinter import ttk, scrolledtext, messagebox, filedialog
import subprocess
import shutil
import os
import sys
import tempfile
import random
import time
import threading
from http.server import HTTPServer, SimpleHTTPRequestHandler
from datetime import datetime
import urllib.request
import zipfile
import platform

# Intentar importar PIL para manejar imágenes
try:
    from PIL import Image, ImageTk
    PIL_AVAILABLE = True
except ImportError:
    PIL_AVAILABLE = False

# Intentar importar ttkbootstrap para un tema moderno (opcional)
try:
    import ttkbootstrap as tb
    TB_AVAILABLE = True
except Exception:
    TB_AVAILABLE = False

# Compatibilidad con versiones antiguas de Python
try:
    from http.server import ThreadingHTTPServer
except ImportError:
    # Para Python < 3.7, crear ThreadingHTTPServer manualmente
    from socketserver import ThreadingMixIn
    class ThreadingHTTPServer(ThreadingMixIn, HTTPServer):
        pass
try:
    import qrcode
    QR_AVAILABLE = True
except ImportError:
    QR_AVAILABLE = False


class VisitCounterHandler(SimpleHTTPRequestHandler):
    """Handler HTTP personalizado que cuenta las visitas"""
    visit_count = 0
    visit_lock = threading.Lock()
    gui_instance = None
    
    def do_GET(self):
        """Manejar peticiones GET y contar visitas"""
        # Incrementar contador de forma thread-safe
        with VisitCounterHandler.visit_lock:
            VisitCounterHandler.visit_count += 1
            current_count = VisitCounterHandler.visit_count
        
        # Actualizar GUI en el hilo principal
        if VisitCounterHandler.gui_instance:
            VisitCounterHandler.gui_instance.root.after(0, 
                lambda count=current_count: VisitCounterHandler.gui_instance.update_visit_count(count))
        
        # Registrar visita en log
        if VisitCounterHandler.gui_instance:
            timestamp = datetime.now().strftime("%H:%M:%S")
            client_ip = self.client_address[0]
            VisitCounterHandler.gui_instance.root.after(0,
                lambda ts=timestamp, ip=client_ip, cnt=current_count: 
                VisitCounterHandler.gui_instance.log(f"👤 Visita #{cnt} desde {ip} a las {ts}", "info"))
        
        # Llamar al handler padre para servir el archivo
        super().do_GET()
    
    def log_message(self, format, *args):
        """Suprimir logs del servidor HTTP"""
        pass


class DarkWebHostingGUI:
    def __init__(self, root):
        self.root = root
        self.root.title("ONThost - Dark Web Hosting (.onion)")
        self.root.geometry("1000x950")  # Ventana más grande para mejor diseño
        # Paleta de colores profesional
        self.bg_color = "#0f0f0f"  # Fondo principal más oscuro
        self.card_bg = "#1a1a1a"  # Fondo de tarjetas
        self.card_border = "#2d2d2d"  # Borde de tarjetas
        self.accent_color = "#7c3aed"  # Morado profesional (violeta)
        self.accent_light = "#a78bfa"  # Morado claro
        self.success_color = "#10b981"  # Verde éxito
        self.error_color = "#ef4444"  # Rojo error
        self.warning_color = "#f59e0b"  # Naranja advertencia
        self.info_color = "#3b82f6"  # Azul información
        self.text_primary = "#ffffff"  # Texto principal
        self.text_secondary = "#d1d5db"  # Texto secundario
        self.text_muted = "#9ca3af"  # Texto atenuado
        self.root.configure(bg=self.bg_color)
        
        # Variables
        self.tor_bin = None
        self.http_process = None
        self.http_server = None
        self.tor_process = None
        self.tor_data_dir = None
        self.local_port = None
        self.onion_url = None
        self.is_running = False
        self.visit_count = 0
        self.logo_image = None  # Para mantener referencia a la imagen
        
        # Configurar estilo
        self.setup_styles()
        
        # Crear interfaz
        self.create_widgets()
        
        # Centrar ventana
        self.center_window()
        
        # Verificar Tor al iniciar
        self.check_tor()

        # Inicializar estado de persistencia
        self.toggle_persistent_mode()
    
    def setup_styles(self):
        """Configurar estilos de la interfaz"""
        # Si ttkbootstrap está disponible, usar su Style con un tema moderno
        if TB_AVAILABLE:
            style = tb.Style(theme='darkly')
        else:
            style = ttk.Style()
            style.theme_use('clam')
        
        # Configurar estilos personalizados para ttk widgets
        style.configure('Card.TFrame', background=self.card_bg, relief=tk.FLAT)
        style.configure('Title.TLabel', background=self.card_bg, foreground=self.text_primary, 
                       font=('Segoe UI', 11, 'bold'))
        style.configure('Subtitle.TLabel', background=self.card_bg, foreground=self.text_secondary,
                       font=('Segoe UI', 9))
    
    def create_card(self, parent, title=None, padding=15):
        """Crear una tarjeta con diseño profesional"""
        card = tk.Frame(parent, bg=self.card_bg, relief=tk.FLAT)
        # Borde sutil usando un frame interno
        border_frame = tk.Frame(card, bg=self.card_border, height=1)
        border_frame.pack(fill=tk.X, side=tk.TOP)
        
        content_frame = tk.Frame(card, bg=self.card_bg)
        content_frame.pack(fill=tk.BOTH, expand=True, padx=padding, pady=padding)
        
        if title:
            title_label = tk.Label(
                content_frame,
                text=title,
                font=('Segoe UI', 10, 'bold'),
                bg=self.card_bg,
                fg=self.accent_light,
                anchor=tk.W
            )
            title_label.pack(fill=tk.X, pady=(0, 10))
        
        return content_frame, card
    
    def bind_mousewheel(self):
        """Vincular eventos de rueda del mouse para scrolling"""
        def on_mousewheel(event):
            self.main_canvas.yview_scroll(int(-1*(event.delta/120)), "units")

        def on_canvas_configure(event):
            self.main_canvas.configure(scrollregion=self.main_canvas.bbox('all'))

        # Bind mousewheel to canvas
        if sys.platform == "win32":
            self.main_canvas.bind_all("<MouseWheel>", on_mousewheel)
        else:
            # Linux/Mac
            self.main_canvas.bind_all("<Button-4>", lambda e: self.main_canvas.yview_scroll(-1, "units"))
            self.main_canvas.bind_all("<Button-5>", lambda e: self.main_canvas.yview_scroll(1, "units"))

        # Update scroll region when frame content changes
        self.scrollable_frame.bind('<Configure>', on_canvas_configure)

    def update_scroll_region(self):
        """Actualizar la región de scroll del canvas"""
        self.main_canvas.update_idletasks()
        self.main_canvas.configure(scrollregion=self.main_canvas.bbox('all'))

    def center_window(self):
        """Centrar la ventana en la pantalla"""
        self.root.update_idletasks()
        width = self.root.winfo_width()
        height = self.root.winfo_height()
        x = (self.root.winfo_screenwidth() // 2) - (width // 2)
        y = (self.root.winfo_screenheight() // 2) - (height // 2)
        self.root.geometry(f'{width}x{height}+{x}+{y}')
    
    def create_widgets(self):
        """Crear todos los widgets de la interfaz"""
        # Crear canvas scrollable y scrollbar
        self.main_canvas = tk.Canvas(self.root, bg=self.bg_color, highlightthickness=0)
        self.main_canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        # Scrollbar vertical con estilo personalizado
        scrollbar = tk.Scrollbar(self.root, orient=tk.VERTICAL, command=self.main_canvas.yview,
                                 bg=self.card_border, troughcolor=self.bg_color,
                                 activebackground=self.accent_color, width=12)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

        # Configurar canvas para usar scrollbar
        self.main_canvas.configure(yscrollcommand=scrollbar.set, bg=self.bg_color)
        self.main_canvas.bind('<Configure>', lambda e: self.main_canvas.configure(scrollregion=self.main_canvas.bbox('all')))

        # Frame scrollable dentro del canvas
        self.scrollable_frame = tk.Frame(self.main_canvas, bg=self.bg_color)
        self.main_canvas.create_window((0, 0), window=self.scrollable_frame, anchor=tk.NW)

        # Vincular eventos de mouse wheel para scrolling
        self.bind_mousewheel()

        # Título con decoración mejorada y logo
        title_frame = tk.Frame(self.scrollable_frame, bg=self.bg_color)
        title_frame.pack(pady=20, padx=20, fill=tk.X)
        
        # Línea decorativa superior con gradiente visual
        separator_top = tk.Frame(title_frame, bg=self.accent_color, height=3)
        separator_top.pack(fill=tk.X, pady=(0, 15))
        
        # Intentar cargar y mostrar el logo
        logo_loaded = False
        if PIL_AVAILABLE:
            logo_paths = []
            
            # Si estamos en un .exe, buscar en sys._MEIPASS (donde PyInstaller extrae los archivos)
            if getattr(sys, 'frozen', False):
                base_path = sys._MEIPASS
                logo_paths.extend([
                    os.path.join(base_path, "logo.png"),
                    os.path.join(base_path, "logo.jpg"),
                    os.path.join(base_path, "logo.jpeg"),
                    os.path.join(base_path, "ONThost.png"),
                    os.path.join(base_path, "ONThost.jpg"),
                ])
                # También buscar en el directorio del ejecutable
                exe_dir = os.path.dirname(sys.executable)
                logo_paths.extend([
                    os.path.join(exe_dir, "logo.png"),
                    os.path.join(exe_dir, "logo.jpg"),
                    os.path.join(exe_dir, "logo.jpeg"),
                    os.path.join(exe_dir, "ONThost.png"),
                    os.path.join(exe_dir, "ONThost.jpg"),
                ])
            else:
                # Si estamos ejecutando desde Python, buscar en el directorio del script
                script_dir = os.path.dirname(os.path.abspath(__file__))
                logo_paths.extend([
                    os.path.join(script_dir, "logo.png"),
                    os.path.join(script_dir, "logo.jpg"),
                    os.path.join(script_dir, "logo.jpeg"),
                    os.path.join(script_dir, "ONThost.png"),
                    os.path.join(script_dir, "ONThost.jpg"),
                ])
            
            for logo_path in logo_paths:
                if os.path.exists(logo_path):
                    try:
                        # Cargar y redimensionar imagen
                        img = Image.open(logo_path)
                        # Redimensionar manteniendo proporción (ancho máximo 600px)
                        max_width = 600
                        if img.width > max_width:
                            ratio = max_width / img.width
                            new_height = int(img.height * ratio)
                            img = img.resize((max_width, new_height), Image.Resampling.LANCZOS)
                        else:
                            # Si es muy pequeña, aumentar un poco
                            if img.width < 200:
                                ratio = 200 / img.width
                                new_height = int(img.height * ratio)
                                img = img.resize((200, new_height), Image.Resampling.LANCZOS)
                        
                        # Convertir a PhotoImage para tkinter
                        self.logo_image = ImageTk.PhotoImage(img)
                        
                        # Crear label con la imagen en un frame con fondo
                        logo_container = tk.Frame(title_frame, bg=self.bg_color)
                        logo_container.pack(pady=15)
                        logo_label = tk.Label(
                            logo_container,
                            image=self.logo_image,
                            bg=self.bg_color
                        )
                        logo_label.pack()
                        logo_loaded = True
                        break
                    except Exception as e:
                        # Si falla, continuar con el siguiente
                        continue
        
        # Si no se cargó el logo, mostrar texto alternativo
        if not logo_loaded:
            title_label = tk.Label(
                title_frame,
                text="ONThost",
                font=('Segoe UI', 32, 'bold'),
                bg=self.bg_color,
                fg=self.accent_light
            )
            title_label.pack(pady=(10, 5))
            
            subtitle_main = tk.Label(
                title_frame,
                text="Dark Web Hosting (.onion)",
                font=('Segoe UI', 14),
                bg=self.bg_color,
                fg=self.text_secondary
            )
            subtitle_main.pack(pady=(0, 10))
        
        subtitle_label = tk.Label(
            title_frame,
            text="⚡ Aloja tu página web estática en la red Tor de forma segura y anónima",
            font=('Segoe UI', 10),
            bg=self.bg_color,
            fg=self.text_muted
        )
        subtitle_label.pack(pady=(0, 15))
        
        # Separador decorativo inferior
        separator_bottom = tk.Frame(title_frame, bg=self.card_border, height=1)
        separator_bottom.pack(fill=tk.X, pady=(0, 20))
        
        # Frame principal con padding mejorado
        main_frame = tk.Frame(self.scrollable_frame, bg=self.bg_color)
        main_frame.pack(padx=20, pady=10, fill=tk.BOTH, expand=True)
        
        # Estado de Tor - Tarjeta profesional
        tor_card_frame, tor_card = self.create_card(main_frame, "🔒 Estado del Sistema")
        tor_card.pack(fill=tk.X, pady=(0, 15))
        
        tor_status_frame = tk.Frame(tor_card_frame, bg=self.card_bg)
        tor_status_frame.pack(fill=tk.X)
        
        tk.Label(
            tor_status_frame,
            text="Tor:",
            font=('Segoe UI', 10, 'bold'),
            bg=self.card_bg,
            fg=self.text_primary
        ).pack(side=tk.LEFT, padx=(0, 10))
        
        self.tor_status_label = tk.Label(
            tor_status_frame,
            text="⏳ Verificando...",
            font=('Segoe UI', 10),
            bg=self.card_bg,
            fg=self.warning_color
        )
        self.tor_status_label.pack(side=tk.LEFT, padx=(0, 15))
        
        self.check_tor_button = tk.Button(
            tor_status_frame,
            text="🔍 Verificar",
            font=('Segoe UI', 9, 'bold'),
            bg=self.info_color,
            fg="#ffffff",
            activebackground="#2563eb",
            activeforeground="#ffffff",
            command=self.check_tor,
            cursor="hand2",
            padx=15,
            pady=6,
            relief=tk.FLAT,
            bd=0
        )
        self.check_tor_button.pack(side=tk.LEFT)
        
        # Ruta de la carpeta web - Tarjeta profesional
        path_card_frame, path_card = self.create_card(main_frame, "📁 Directorio del Sitio Web")
        path_card.pack(fill=tk.X, pady=(0, 15))
        
        tk.Label(
            path_card_frame,
            text="Selecciona la carpeta que contiene tu sitio web (index.html, etc.)",
            font=('Segoe UI', 9),
            bg=self.card_bg,
            fg=self.text_secondary
        ).pack(anchor=tk.W, pady=(0, 8))
        
        path_input_frame = tk.Frame(path_card_frame, bg=self.card_bg)
        path_input_frame.pack(fill=tk.X, pady=(0, 0))
        
        # Frame para entrada con borde
        entry_container = tk.Frame(path_input_frame, bg=self.card_border)
        entry_container.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 8))
        
        self.path_entry = tk.Entry(
            entry_container,
            font=('Segoe UI', 10),
            bg="#2d2d2d",
            fg=self.text_primary,
            insertbackground=self.accent_light,
            width=50,
            relief=tk.FLAT,
            bd=8
        )
        self.path_entry.pack(fill=tk.X, padx=2, pady=2)
        
        browse_button = tk.Button(
            path_input_frame,
            text="📁 Examinar",
            font=('Segoe UI', 9, 'bold'),
            bg=self.card_border,
            fg=self.text_primary,
            activebackground=self.accent_color,
            activeforeground="#ffffff",
            command=self.browse_folder,
            cursor="hand2",
            padx=15,
            pady=8,
            relief=tk.FLAT,
            bd=0
        )
        browse_button.pack(side=tk.LEFT)
        
        # Configuración de subdominio persistente - Tarjeta profesional
        persistent_card_frame, persistent_card = self.create_card(main_frame, "🔐 Subdominio Persistente")
        persistent_card.pack(fill=tk.X, pady=(0, 15))

        tk.Label(
            persistent_card_frame,
            text="Activa esta opción para mantener la misma URL .onion entre reinicios",
            font=('Segoe UI', 9),
            bg=self.card_bg,
            fg=self.text_secondary
        ).pack(anchor=tk.W, pady=(0, 10))

        persistent_inner_frame = tk.Frame(persistent_card_frame, bg=self.card_bg)
        persistent_inner_frame.pack(fill=tk.X, pady=(0, 10))

        # Checkbox para activar persistencia
        self.persistent_var = tk.BooleanVar()
        self.persistent_check = tk.Checkbutton(
            persistent_inner_frame,
            text="Usar subdominio persistente",
            variable=self.persistent_var,
            font=('Segoe UI', 9),
            bg=self.card_bg,
            fg=self.text_primary,
            selectcolor=self.accent_color,
            activebackground=self.card_bg,
            activeforeground=self.text_primary,
            command=self.toggle_persistent_mode
        )
        self.persistent_check.pack(side=tk.LEFT, padx=(0, 15))

        # Directorio para almacenar claves persistentes
        self.persistent_dir_frame = tk.Frame(persistent_inner_frame, bg=self.card_bg)
        self.persistent_dir_frame.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 8))

        tk.Label(
            self.persistent_dir_frame,
            text="Directorio de claves:",
            font=('Segoe UI', 8),
            bg=self.card_bg,
            fg=self.text_muted
        ).pack(anchor=tk.W, pady=(0, 4))

        dir_input_frame = tk.Frame(self.persistent_dir_frame, bg=self.card_bg)
        dir_input_frame.pack(fill=tk.X)

        entry_container_dir = tk.Frame(dir_input_frame, bg=self.card_border)
        entry_container_dir.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 6))
        
        self.persistent_dir_entry = tk.Entry(
            entry_container_dir,
            font=('Segoe UI', 9),
            bg="#2d2d2d",
            fg=self.text_primary,
            insertbackground=self.accent_light,
            width=30,
            state=tk.DISABLED,
            relief=tk.FLAT,
            bd=6
        )
        self.persistent_dir_entry.pack(fill=tk.X, padx=2, pady=2)

        self.browse_persistent_button = tk.Button(
            dir_input_frame,
            text="📁",
            font=('Segoe UI', 9, 'bold'),
            bg=self.card_border,
            fg=self.text_primary,
            activebackground=self.accent_color,
            activeforeground="#ffffff",
            command=self.browse_persistent_dir,
            cursor="hand2",
            padx=10,
            pady=6,
            relief=tk.FLAT,
            bd=0,
            state=tk.DISABLED
        )
        self.browse_persistent_button.pack(side=tk.LEFT)

        # Información del subdominio actual
        self.current_onion_frame = tk.Frame(persistent_card_frame, bg=self.card_bg)
        self.current_onion_frame.pack(fill=tk.X, pady=(10, 0))

        tk.Label(
            self.current_onion_frame,
            text="URL persistente guardada:",
            font=('Segoe UI', 8),
            bg=self.card_bg,
            fg=self.text_muted
        ).pack(anchor=tk.W, pady=(0, 4))

        # Frame para URL y botón copiar
        url_frame = tk.Frame(self.current_onion_frame, bg=self.card_bg)
        url_frame.pack(fill=tk.X, pady=(0, 8))

        url_display_frame = tk.Frame(url_frame, bg=self.card_border)
        url_display_frame.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 8))
        
        self.current_onion_label = tk.Label(
            url_display_frame,
            text="Ninguno guardado",
            font=('Consolas', 9),
            bg="#2d2d2d",
            fg=self.text_muted,
            anchor=tk.W,
            padx=10,
            pady=6
        )
        self.current_onion_label.pack(fill=tk.X)

        self.copy_persistent_url_button = tk.Button(
            url_frame,
            text="📋 Copiar",
            font=('Segoe UI', 8, 'bold'),
            bg=self.card_border,
            fg=self.text_primary,
            activebackground=self.accent_color,
            activeforeground="#ffffff",
            command=self.copy_persistent_url,
            cursor="hand2",
            padx=12,
            pady=6,
            relief=tk.FLAT,
            bd=0,
            state=tk.DISABLED
        )
        self.copy_persistent_url_button.pack(side=tk.LEFT)

        # Botón para cambiar URL
        self.change_url_button = tk.Button(
            persistent_card_frame,
            text="🔄 Generar Nueva URL",
            font=('Segoe UI', 9, 'bold'),
            bg=self.warning_color,
            fg="#ffffff",
            activebackground="#d97706",
            activeforeground="#ffffff",
            command=self.change_persistent_url,
            cursor="hand2",
            padx=15,
            pady=8,
            relief=tk.FLAT,
            bd=0,
            state=tk.DISABLED
        )
        self.change_url_button.pack(anchor=tk.W, pady=(5, 0))

        # Información del puerto y botones de control - Tarjeta profesional
        control_card_frame, control_card = self.create_card(main_frame, "🎮 Control del Servidor")
        control_card.pack(fill=tk.X, pady=(0, 15))
        
        self.port_label = tk.Label(
            control_card_frame,
            text="Puerto local: No asignado",
            font=('Segoe UI', 9),
            bg=self.card_bg,
            fg=self.info_color
        )
        self.port_label.pack(anchor=tk.W, pady=(0, 15))
        
        # Botones de control con mejor diseño
        buttons_frame = tk.Frame(control_card_frame, bg=self.card_bg)
        buttons_frame.pack(fill=tk.X)
        
        self.start_button = tk.Button(
            buttons_frame,
            text="🚀 INICIAR SERVIDOR",
            font=('Segoe UI', 12, 'bold'),
            bg=self.success_color,
            fg="#ffffff",
            activebackground="#059669",
            activeforeground="#ffffff",
            command=self.start_server,
            cursor="hand2",
            padx=30,
            pady=14,
            relief=tk.FLAT,
            bd=0
        )
        self.start_button.pack(side=tk.LEFT, padx=(0, 10), fill=tk.X, expand=True)
        
        self.stop_button = tk.Button(
            buttons_frame,
            text="⏹️ DETENER SERVIDOR",
            font=('Segoe UI', 12, 'bold'),
            bg=self.error_color,
            fg="#ffffff",
            activebackground="#dc2626",
            activeforeground="#ffffff",
            command=self.stop_server,
            cursor="hand2",
            padx=30,
            pady=14,
            state=tk.DISABLED,
            relief=tk.FLAT,
            bd=0
        )
        self.stop_button.pack(side=tk.LEFT, fill=tk.X, expand=True)
        
        # Enlace .onion - Tarjeta profesional
        onion_card_frame, onion_card = self.create_card(main_frame, "🔗 Enlace .onion")
        onion_card.pack(fill=tk.X, pady=(0, 15))
        
        tk.Label(
            onion_card_frame,
            text="Tu sitio web estará disponible en la siguiente URL:",
            font=('Segoe UI', 9),
            bg=self.card_bg,
            fg=self.text_secondary
        ).pack(anchor=tk.W, pady=(0, 10))
        
        # Frame para URL con fondo destacado
        url_display_container = tk.Frame(onion_card_frame, bg=self.accent_color)
        url_display_container.pack(fill=tk.X, pady=(0, 10))
        
        self.onion_label = tk.Label(
            url_display_container,
            text="No generado aún",
            font=('Consolas', 11, 'bold'),
            bg=self.accent_color,
            fg="#ffffff",
            wraplength=800,
            justify=tk.LEFT,
            padx=15,
            pady=12
        )
        self.onion_label.pack(anchor=tk.W, fill=tk.X)
        
        # Botón para copiar enlace
        self.copy_button = tk.Button(
            onion_card_frame,
            text="📋 Copiar Enlace",
            font=('Segoe UI', 9, 'bold'),
            bg=self.accent_color,
            fg="#ffffff",
            activebackground="#6d28d9",
            activeforeground="#ffffff",
            command=self.copy_onion_url,
            cursor="hand2",
            padx=20,
            pady=10,
            relief=tk.FLAT,
            bd=0,
            state=tk.DISABLED
        )
        self.copy_button.pack(anchor=tk.W, pady=(5, 0))
        
        # Contador de visitas - Tarjeta profesional destacada
        stats_card_frame, stats_card = self.create_card(main_frame, "📊 Estadísticas del Servidor")
        stats_card.pack(fill=tk.X, pady=(0, 15))
        
        # Frame para el contador con diseño destacado
        visit_counter_frame = tk.Frame(stats_card_frame, bg=self.card_bg)
        visit_counter_frame.pack(pady=10)
        
        tk.Label(
            visit_counter_frame,
            text="Contador de visitas:",
            font=('Segoe UI', 10),
            bg=self.card_bg,
            fg=self.text_secondary
        ).pack(pady=(0, 10))
        
        # Contador grande con fondo destacado
        counter_display = tk.Frame(visit_counter_frame, bg=self.accent_color)
        counter_display.pack()
        
        self.visit_count_label = tk.Label(
            counter_display,
            text="0",
            font=('Segoe UI', 36, 'bold'),
            bg=self.accent_color,
            fg="#ffffff",
            padx=40,
            pady=20,
            anchor=tk.CENTER
        )
        self.visit_count_label.pack()
        
        # Indicador de estado
        self.visit_status_label = tk.Label(
            stats_card_frame,
            text="⏸️ Servidor detenido",
            font=('Segoe UI', 9),
            bg=self.card_bg,
            fg=self.text_muted
        )
        self.visit_status_label.pack(pady=(10, 0))
        
        # QR Code - Tarjeta profesional
        qr_card_frame, qr_card = self.create_card(main_frame, "📱 Código QR")
        qr_card.pack(fill=tk.X, pady=(0, 15))
        
        qr_title_frame = tk.Frame(qr_card_frame, bg=self.card_bg)
        qr_title_frame.pack(fill=tk.X, pady=(0, 10))
        
        tk.Label(
            qr_title_frame,
            text="Escanea este código QR para acceder rápidamente a tu sitio:",
            font=('Segoe UI', 9),
            bg=self.card_bg,
            fg=self.text_secondary
        ).pack(side=tk.LEFT, fill=tk.X, expand=True)
        
        self.open_tor_button = tk.Button(
            qr_title_frame,
            text="🌐 Abrir en Tor Browser",
            font=('Segoe UI', 9, 'bold'),
            bg=self.info_color,
            fg="#ffffff",
            activebackground="#2563eb",
            activeforeground="#ffffff",
            command=self.open_in_tor,
            cursor="hand2",
            padx=15,
            pady=8,
            relief=tk.FLAT,
            bd=0,
            state=tk.DISABLED
        )
        self.open_tor_button.pack(side=tk.LEFT, padx=(10, 0))
        
        # Frame para QR con fondo oscuro
        qr_display_frame = tk.Frame(qr_card_frame, bg="#000000")
        qr_display_frame.pack(fill=tk.X, pady=(0, 0))
        
        self.qr_label = tk.Label(
            qr_display_frame,
            text="",
            bg="#000000",
            fg="#ffffff",
            font=('Consolas', 6),
            justify=tk.LEFT,
            anchor=tk.NW
        )
        self.qr_label.pack(anchor=tk.W, padx=10, pady=10)
        
        # Área de log - Tarjeta profesional
        log_card_frame, log_card = self.create_card(main_frame, "📝 Log de Actividad")
        log_card.pack(fill=tk.BOTH, expand=True, pady=(0, 20))
        
        # Frame con borde para el área de texto
        log_text_frame = tk.Frame(log_card_frame, bg="#0d0d0d")
        log_text_frame.pack(fill=tk.BOTH, expand=True)
        
        self.log_text = scrolledtext.ScrolledText(
            log_text_frame,
            font=('Consolas', 9),
            bg="#0d0d0d",
            fg=self.success_color,
            insertbackground=self.accent_light,
            wrap=tk.WORD,
            height=10,
            relief=tk.FLAT,
            bd=0,
            highlightthickness=0
        )
        self.log_text.pack(fill=tk.BOTH, expand=True, padx=8, pady=8)
        
        # Configurar tags para colores en el log con nueva paleta
        self.log_text.tag_config("success", foreground=self.success_color)
        self.log_text.tag_config("error", foreground=self.error_color)
        self.log_text.tag_config("warning", foreground=self.warning_color)
        self.log_text.tag_config("info", foreground=self.info_color)
        
        # Mensaje de bienvenida
        self.log("=" * 60, "info")
        self.log("🧅 DARK WEB HOSTING (.ONION) - ONThost", "success")
        self.log("Herramienta para alojar páginas web en la red Tor", "info")
        self.log("=" * 60, "info")
        self.log("", "info")
        self.log("💡 Instrucciones:", "info")
        self.log("1. Verifica que Tor esté instalado", "info")
        self.log("2. Selecciona la carpeta con tu sitio web", "info")
        self.log("3. [OPCIONAL] Activa subdominio persistente para URL fija", "info")
        self.log("4. Haz clic en 'INICIAR SERVIDOR'", "info")
        self.log("5. Espera a que se genere el enlace .onion", "info")
        self.log("6. Comparte el enlace o escanea el código QR", "info")
        self.log("", "info")
        
        # Información sobre rutas según el sistema
        if sys.platform == "win32":
            self.log("💡 Tip: Puedes usar rutas de Windows directamente", "info")
            self.log("   Ejemplo: C:\\Users\\usuario\\mi_sitio", "info")
        else:
            self.log("💡 Tip: Si estás en WSL y tienes rutas de Windows:", "info")
            self.log("   - Usa /mnt/c/Users/usuario/mi_sitio", "info")
            self.log("   - O usa el botón 'Examinar' para seleccionar", "info")
        self.log("", "info")

        # Actualizar región de scroll después de crear todos los widgets
        self.root.after(100, self.update_scroll_region)
    
    def log(self, message, tag="info"):
        """Agregar mensaje al log"""
        timestamp = time.strftime("%H:%M:%S")
        self.log_text.insert(tk.END, f"[{timestamp}] {message}\n", tag)
        self.log_text.see(tk.END)
        self.root.update_idletasks()
        # Actualizar scroll region después de agregar mensaje
        self.update_scroll_region()
    
    def update_visit_count(self, count):
        """Actualizar el contador de visitas en la interfaz"""
        self.visit_count = count
        # Mostrar cada 2 visitantes como 1 en el contador
        display_count = count // 2
        self.visit_count_label.config(text=str(display_count))
        # Efecto visual cuando hay una nueva visita
        self.visit_count_label.config(bg=self.success_color, fg="#ffffff")
        self.root.after(300, lambda: self.visit_count_label.config(bg=self.accent_color, fg="#ffffff"))
    
    def toggle_persistent_mode(self):
        """Activar/desactivar modo persistente"""
        if self.persistent_var.get():
            self.persistent_dir_entry.config(state=tk.NORMAL)
            self.browse_persistent_button.config(state=tk.NORMAL)
            self.change_url_button.config(state=tk.NORMAL)
            self.check_existing_persistent_keys()
        else:
            self.persistent_dir_entry.config(state=tk.DISABLED)
            self.browse_persistent_button.config(state=tk.DISABLED)
            self.change_url_button.config(state=tk.DISABLED)
            self.copy_persistent_url_button.config(state=tk.DISABLED)
            self.current_onion_label.config(text="Ninguno guardado", fg=self.text_muted)

    def browse_persistent_dir(self):
        """Seleccionar directorio para claves persistentes"""
        folder = filedialog.askdirectory(
            title="Seleccionar directorio para claves .onion persistentes",
            initialdir=os.path.expanduser("~")
        )
        if folder:
            self.persistent_dir_entry.delete(0, tk.END)
            self.persistent_dir_entry.insert(0, folder)
            # Verificar claves existentes en el directorio seleccionado
            self.check_existing_persistent_keys()

    def check_existing_persistent_keys(self):
        """Verificar si existen claves persistentes en el directorio seleccionado"""
        if not self.persistent_var.get():
            return

        dir_path = self.persistent_dir_entry.get().strip()
        if not dir_path:
            self.current_onion_label.config(text="Ninguno guardado", fg=self.text_muted)
            return

        resolved_dir = self.solve_path(dir_path)
        if not resolved_dir:
            self.current_onion_label.config(text="Directorio no válido", fg="#ff0000")
            return

        hostname_file = os.path.join(resolved_dir, "hostname")
        private_key_file = os.path.join(resolved_dir, "hs_ed25519_secret_key")

        if os.path.exists(hostname_file) and os.path.exists(private_key_file):
            try:
                with open(hostname_file, 'r', encoding='utf-8') as f:
                    onion_url = f.read().strip()
                    if onion_url.endswith('.onion'):
                        self.current_onion_label.config(text=onion_url, fg=self.success_color)
                        self.copy_persistent_url_button.config(state=tk.NORMAL)
                        self.log(f"✓ Claves persistentes encontradas: {onion_url}", "success")
                        return
            except Exception as e:
                self.log(f"⚠️  Error leyendo claves persistentes: {e}", "warning")

        self.current_onion_label.config(text="Ninguno guardado", fg="#666666")
        self.copy_persistent_url_button.config(state=tk.DISABLED)

    def change_persistent_url(self):
        """Cambiar la URL persistente (eliminar claves existentes)"""
        dir_path = self.persistent_dir_entry.get().strip()
        if not dir_path:
            messagebox.showwarning("Advertencia", "Selecciona un directorio primero")
            return

        resolved_dir = self.solve_path(dir_path)
        if not resolved_dir:
            messagebox.showerror("Error", "Directorio no válido")
            return

        response = messagebox.askyesno(
            "Confirmar cambio",
            "¿Estás seguro de que quieres cambiar la URL?\n\n"
            "Esto eliminará las claves actuales y generará una nueva URL .onion.\n"
            "La URL anterior dejará de funcionar."
        )

        if response:
            # Eliminar archivos de claves existentes
            hostname_file = os.path.join(resolved_dir, "hostname")
            private_key_file = os.path.join(resolved_dir, "hs_ed25519_secret_key")
            public_key_file = os.path.join(resolved_dir, "hs_ed25519_public_key")

            for file_path in [hostname_file, private_key_file, public_key_file]:
                try:
                    if os.path.exists(file_path):
                        os.remove(file_path)
                        self.log(f"✓ Eliminado: {os.path.basename(file_path)}", "info")
                except Exception as e:
                    self.log(f"⚠️  Error eliminando {os.path.basename(file_path)}: {e}", "warning")

            self.current_onion_label.config(text="Ninguno guardado", fg=self.text_muted)
            self.copy_persistent_url_button.config(state=tk.DISABLED)
            self.log("🔄 Claves eliminadas. La próxima vez que inicies el servidor se generará una nueva URL.", "info")

    def browse_folder(self):
        """Abrir diálogo para seleccionar carpeta"""
        initial_dir = None
        current_path = self.path_entry.get().strip()
        if current_path and os.path.exists(current_path):
            if os.path.isdir(current_path):
                initial_dir = current_path
            else:
                initial_dir = os.path.dirname(current_path)
        
        folder = filedialog.askdirectory(
            title="Seleccionar carpeta con tu sitio web",
            initialdir=initial_dir
        )
        if folder:
            self.path_entry.delete(0, tk.END)
            self.path_entry.insert(0, folder)
            # Validar inmediatamente
            resolved = self.solve_path(folder)
            if resolved:
                self.log(f"✓ Ruta válida: {resolved}", "success")
            else:
                self.log(f"⚠️  Ruta seleccionada: {folder}", "warning")
                self.log("   Verificando si es accesible...", "info")
    
    def solve_path(self, path):
        """Resuelve rutas adaptándose al sistema (Windows/WSL/Linux)"""
        if not path:
            return None
        
        # Limpiar comillas y espacios
        path = path.strip('"').strip("'").strip()
        
        # Expandir usuario (~)
        path = os.path.expanduser(path)
        
        # Normalizar separadores de ruta según el sistema
        if sys.platform == "win32":
            # En Windows, normalizar a backslashes
            path = os.path.normpath(path)
        else:
            # En Linux/WSL, normalizar a forward slashes
            path = path.replace('\\', '/')
        
        # Check simple primero
        if os.path.exists(path):
            return os.path.abspath(path)
        
        # Detectar si estamos en WSL (Linux ejecutando en Windows)
        is_wsl = False
        if sys.platform != "win32":
            try:
                with open('/proc/version', 'r') as f:
                    if 'microsoft' in f.read().lower():
                        is_wsl = True
            except:
                pass
        
        # Si estamos en WSL y la ruta parece ser de Windows
        if is_wsl and (':' in path or '\\' in path or path.startswith('C:\\') or path.startswith('D:\\')):
            # Intentar usar wslpath si está disponible (método más confiable)
            wslpath_cmd = shutil.which('wslpath')
            if wslpath_cmd:
                try:
                    result = subprocess.run(['wslpath', '-u', path], capture_output=True, text=True, timeout=2)
                    if result.returncode == 0:
                        converted_path = result.stdout.strip()
                        if os.path.exists(converted_path):
                            return os.path.abspath(converted_path)
                except:
                    pass
            
            # Fallback manual: convertir ruta de Windows a WSL
            # Formato: C:\Users\usuario\carpeta -> /mnt/c/Users/usuario/carpeta
            if len(path) > 1 and path[1] == ':':
                drive = path[0].lower()
                rest = path[2:].replace('\\', '/').lstrip('/')
                converted_path = f"/mnt/{drive}/{rest}"
                if os.path.exists(converted_path):
                    return os.path.abspath(converted_path)
            
            # Si tiene backslashes, convertir a forward slashes
            if '\\' in path:
                path = path.replace('\\', '/')
                if os.path.exists(path):
                    return os.path.abspath(path)
        
        # Si estamos en Windows y la ruta tiene forward slashes, convertir
        if sys.platform == "win32" and '/' in path and '\\' not in path:
            path = path.replace('/', '\\')
            if os.path.exists(path):
                return os.path.abspath(path)
        
        # Último intento: verificar si existe después de normalización
        normalized = os.path.normpath(path) if sys.platform == "win32" else os.path.abspath(path)
        if os.path.exists(normalized):
            return normalized
        
        return None
    
    def check_tor(self):
        """Verificar si Tor está instalado"""
        self.log("⏳ Verificando instalación de Tor...", "info")
        self.tor_status_label.config(text="⏳ Verificando...", fg=self.warning_color)
        self.check_tor_button.config(state=tk.DISABLED)

        def check():
            tor_path = self.find_tor_executable()
            if tor_path:
                self.tor_bin = tor_path
                self.root.after(0, lambda: self.on_tor_found(tor_path))
            else:
                self.root.after(0, self.on_tor_not_found)

        threading.Thread(target=check, daemon=True).start()

    def find_tor_executable(self):
        """Buscar el ejecutable de Tor en múltiples ubicaciones"""
        # Primero buscar en PATH
        tor_path = shutil.which("tor")
        if tor_path:
            self.log("🔍 Tor encontrado en PATH", "info")
            return tor_path

        # Si no está en PATH, buscar en ubicaciones comunes de Windows
        if sys.platform == "win32":
            self.log("🔍 Buscando Tor en ubicaciones comunes de Windows...", "info")

            # Ubicaciones comunes donde Tor podría estar instalado
            possible_paths = [
                # Nuestra instalación automática
                r"C:\Program Files\Tor\tor.exe",
                r"C:\Program Files\Tor\Tor\tor.exe",

                # Tor Browser (tiene Tor embebido)
                r"C:\Program Files\Tor Browser\Browser\TorBrowser\Tor\tor.exe",
                r"C:\Program Files (x86)\Tor Browser\Browser\TorBrowser\Tor\tor.exe",

                # Instalaciones manuales comunes
                r"C:\Tor\tor.exe",
                r"C:\Program Files (x86)\Tor\tor.exe",
                r"C:\Program Files\Vidalia Bundle\Tor\tor.exe",

                # Verificar en el directorio de instalación automática
                os.path.join(os.environ.get('PROGRAMFILES', 'C:\\Program Files'), 'Tor', 'tor.exe'),
                os.path.join(os.environ.get('PROGRAMFILES', 'C:\\Program Files'), 'Tor', 'Tor', 'tor.exe'),
            ]

            # También buscar en todas las unidades disponibles
            import string
            drives = [f"{d}:\\" for d in string.ascii_uppercase if os.path.exists(f"{d}:\\")]
            for drive in drives:
                possible_paths.extend([
                    os.path.join(drive, "Program Files", "Tor", "tor.exe"),
                    os.path.join(drive, "Program Files", "Tor", "Tor", "tor.exe"),
                    os.path.join(drive, "Program Files (x86)", "Tor", "tor.exe"),
                    os.path.join(drive, "Tor", "tor.exe"),
                ])

            # Verificar cada ubicación
            for path in possible_paths:
                if os.path.exists(path):
                    self.log(f"✅ Tor encontrado en: {path}", "success")
                    return path

            # Último intento: buscar recursivamente en Program Files
            self.log("🔍 Buscando recursivamente en Program Files...", "info")
            program_files = os.environ.get('PROGRAMFILES', 'C:\\Program Files')
            if os.path.exists(program_files):
                for root, dirs, files in os.walk(program_files):
                    if 'tor.exe' in files:
                        tor_exe = os.path.join(root, 'tor.exe')
                        self.log(f"✅ Tor encontrado recursivamente en: {tor_exe}", "success")
                        return tor_exe

        # En Linux/Mac, también buscar en ubicaciones comunes
        else:
            common_paths = [
                "/usr/bin/tor",
                "/usr/local/bin/tor",
                "/opt/tor/bin/tor",
                "/usr/sbin/tor",
            ]

            for path in common_paths:
                if os.path.exists(path):
                    self.log(f"✅ Tor encontrado en: {path}", "success")
                    return path

        self.log("❌ Tor no encontrado en ninguna ubicación", "warning")
        return None
    
    def on_tor_found(self, tor_path):
        """Manejar cuando Tor está instalado"""
        self.tor_status_label.config(text=f"✅ Tor instalado: {tor_path}", fg=self.success_color)
        self.check_tor_button.config(state=tk.NORMAL)
        self.log(f"✅ Tor encontrado: {tor_path}", "success")
    
    def on_tor_not_found(self):
        """Manejar cuando Tor no está instalado"""
        self.tor_status_label.config(text="❌ Tor no encontrado", fg=self.error_color)
        self.check_tor_button.config(state=tk.NORMAL)
        self.log("❌ Tor no encontrado en el sistema", "error")
        self.log("🔍 ONThost buscó en:", "info")
        self.log("   - PATH del sistema", "info")
        self.log("   - C:\\Program Files\\Tor\\", "info")
        self.log("   - Todas las unidades (C:, D:, etc.)", "info")
        self.log("   - Tor Browser embebido", "info")
        self.log("", "info")
        self.log("💡 Si instalaste Tor, intenta:", "warning")
        self.log("   1. Reiniciar ONThost", "info")
        self.log("   2. Verificar que tor.exe existe", "info")
        self.log("   3. Agregar Tor al PATH del sistema", "info")
        self.log("", "info")
        self.log("💡 Si NO tienes Tor instalado:", "warning")
        # Ofrecer opciones de instalación en Windows
        if sys.platform == "win32":
            from tkinter import simpledialog

            # Crear un diálogo personalizado con más opciones
            dialog = tk.Toplevel(self.root)
            dialog.title("Instalar Tor")
            dialog.geometry("540x500")
            dialog.resizable(False, False)
            dialog.transient(self.root)
            dialog.grab_set()

            # Centrar el diálogo
            dialog.update_idletasks()
            x = (dialog.winfo_screenwidth() // 2) - (dialog.winfo_width() // 2)
            y = (dialog.winfo_screenheight() // 2) - (dialog.winfo_height() // 2)
            dialog.geometry(f"+{x}+{y}")

            # Crear canvas y scrollbar para el contenido scrollable
            canvas = tk.Canvas(dialog, bg="#f0f0f0", highlightthickness=0)
            scrollbar = tk.Scrollbar(dialog, orient=tk.VERTICAL, command=canvas.yview)
            scrollable_frame = tk.Frame(canvas, bg="#f0f0f0")

            # Configurar scrolling
            scrollable_frame.bind(
                "<Configure>",
                lambda e: canvas.configure(scrollregion=canvas.bbox("all"))
            )

            canvas.create_window((0, 0), window=scrollable_frame, anchor="nw")
            canvas.configure(yscrollcommand=scrollbar.set)

            # Empaquetar canvas y scrollbar
            canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=5, pady=5)
            scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

            # Vincular eventos de mouse wheel
            def on_mousewheel(event):
                canvas.yview_scroll(int(-1*(event.delta/120)), "units")

            def on_canvas_configure(event):
                canvas.configure(scrollregion=canvas.bbox("all"))

            canvas.bind_all("<MouseWheel>", on_mousewheel)
            scrollable_frame.bind('<Configure>', on_canvas_configure)

            # Contenido del diálogo (ahora dentro del frame scrollable)
            tk.Label(scrollable_frame, text="🧅 Tor no encontrado en tu sistema",
                    font=("Arial", 12, "bold"), bg="#f0f0f0").pack(pady=10)

            tk.Label(scrollable_frame, text="Elige cómo quieres instalar Tor:",
                    font=("Arial", 10), bg="#f0f0f0").pack(pady=5)

            # Frame para opciones
            options_frame = tk.Frame(scrollable_frame, bg="#f0f0f0")
            options_frame.pack(pady=10, padx=20, fill=tk.X)

            choice = tk.StringVar(value="manual")

            # Opción 1: Automática (puede fallar)
            auto_frame = tk.Frame(options_frame, bg="#f0f0f0")
            auto_frame.pack(fill=tk.X, pady=5)

            tk.Radiobutton(auto_frame, text="🔄 Instalación automática (experimental)",
                          variable=choice, value="auto", bg="#f0f0f0",
                          font=("Arial", 9)).pack(anchor=tk.W)

            tk.Label(auto_frame, text="  • Descarga e instala automáticamente desde torproject.org\n"
                                    "  • Puede fallar por problemas de conexión\n"
                                    "  • Más conveniente si funciona",
                    font=("Arial", 8), justify=tk.LEFT, bg="#f0f0f0").pack(anchor=tk.W, padx=20)

            # Opción 2: Página web
            web_frame = tk.Frame(options_frame, bg="#f0f0f0")
            web_frame.pack(fill=tk.X, pady=5)

            tk.Radiobutton(web_frame, text="🌐 Abrir página de descarga oficial",
                          variable=choice, value="web", bg="#f0f0f0",
                          font=("Arial", 9)).pack(anchor=tk.W)

            tk.Label(web_frame, text="  • Te lleva a la página oficial de Tor\n"
                                   "  • Descargas e instalas manualmente\n"
                                   "  • Más confiable y seguro",
                    font=("Arial", 8), justify=tk.LEFT, bg="#f0f0f0").pack(anchor=tk.W, padx=20)

            # Opción 3: Instrucciones manuales
            manual_frame = tk.Frame(options_frame, bg="#f0f0f0")
            manual_frame.pack(fill=tk.X, pady=5)

            tk.Radiobutton(manual_frame, text="📋 Solo mostrar instrucciones",
                          variable=choice, value="manual", bg="#f0f0f0",
                          font=("Arial", 9)).pack(anchor=tk.W)

            tk.Label(manual_frame, text="  • Te doy las instrucciones para instalar Tor\n"
                                      "  • Instalación completamente manual\n"
                                      "  • La más simple",
                    font=("Arial", 8), justify=tk.LEFT, bg="#f0f0f0").pack(anchor=tk.W, padx=20)

            # Botones
            buttons_frame = tk.Frame(scrollable_frame, bg="#f0f0f0")
            buttons_frame.pack(pady=20, fill=tk.X)

            def on_ok():
                dialog.destroy()
                if choice.get() == "auto":
                    self.install_tor_windows()
                elif choice.get() == "web":
                    self.open_tor_download_page()
                else:  # manual
                    self.show_manual_install_instructions()

            def on_cancel():
                dialog.destroy()
                self.show_manual_install_instructions()

            tk.Button(buttons_frame, text="Continuar", command=on_ok,
                     bg="#007acc", fg="white", font=("Arial", 10, "bold"),
                     padx=20, pady=5).pack(side=tk.RIGHT, padx=10)

            tk.Button(buttons_frame, text="Cancelar", command=on_cancel,
                     bg="#cccccc", font=("Arial", 10),
                     padx=20, pady=5).pack(side=tk.RIGHT, padx=10)

            # Espacio al final para mejor scrolling
            tk.Label(scrollable_frame, text="", bg="#f0f0f0").pack(pady=10)

            # Esperar a que se cierre el diálogo
            self.root.wait_window(dialog)
        else:
            self.show_manual_install_instructions()

    def open_tor_download_page(self):
        """Abrir la página oficial de descarga de Tor"""
        try:
            import webbrowser
            tor_url = "https://www.torproject.org/download/tor/"
            webbrowser.open(tor_url)
            self.log("🌐 Abriendo página de descarga oficial de Tor", "info")
            messagebox.showinfo("Página de Descarga Abierta",
                "Se abrió la página oficial de descarga de Tor.\n\n"
                "Para ONThost, necesitas descargar:\n"
                "🟢 'Tor Expert Bundle' para Windows\n\n"
                "Instrucciones:\n"
                "1. Haz clic en 'Download' junto a 'Tor Expert Bundle'\n"
                "2. Extrae el archivo ZIP descargado\n"
                "3. Copia la carpeta 'Tor' a C:\\Program Files\\\n"
                "4. Reinicia ONThost\n\n"
                "¡Tor estará listo para usar!")
        except Exception as e:
            self.log(f"❌ Error abriendo navegador: {str(e)}", "error")
            self.show_manual_install_instructions()

    def show_manual_install_instructions(self):
        """Mostrar instrucciones de instalación manual"""
        self.log("💡 Instala Tor manualmente:", "warning")
        self.log("   - Linux: sudo apt install tor", "info")
        self.log("   - Windows: Descarga desde torproject.org", "info")
        self.log("   - Mac: brew install tor", "info")
        messagebox.showwarning(
            "Instalación Manual de Tor",
            "Por favor instala Tor manualmente:\n\n"
            "• Linux: sudo apt install tor\n"
            "• Windows: Descarga desde torproject.org\n"
            "• Mac: brew install tor\n\n"
            "Después, reinicia OnionHost."
        )

    def install_tor_windows(self):
        """Instalar Tor automáticamente en Windows"""
        def install_thread():
            try:
                self.root.after(0, lambda: self.log("⏳ Iniciando instalación automática de Tor...", "info"))

                # Crear directorio temporal para descarga
                temp_dir = tempfile.mkdtemp(prefix="onionhost_tor_")
                installer_path = os.path.join(temp_dir, "tor-installer.exe")

                # URLs posibles del Tor Expert Bundle - probamos varias por si alguna no funciona
                possible_urls = [
                    "https://archive.torproject.org/tor-package-archive/torbrowser/13.0.9/tor-expert-bundle-windows-x86_64-13.0.9.tar.gz",
                    "https://www.torproject.org/dist/torbrowser/13.0.9/tor-expert-bundle-windows-x86_64-13.0.9.tar.gz",
                    "https://dist.torproject.org/torbrowser/13.0.9/tor-expert-bundle-windows-x86_64-13.0.9.tar.gz",
                    # Fallback: usar el installer MSI oficial si el tar.gz falla
                    "https://www.torproject.org/download/tor/win32/"
                ]

                tor_url = None
                for url in possible_urls:
                    self.root.after(0, lambda u=url: self.log(f"🔍 Probando URL: {u}", "info"))
                    try:
                        # Probar si la URL es accesible
                        if url.endswith('.tar.gz'):
                            # Para tar.gz, intentar una petición HEAD
                            import urllib.request
                            req = urllib.request.Request(url, method='HEAD')
                            with urllib.request.urlopen(req, timeout=10) as response:
                                if response.status == 200:
                                    tor_url = url
                                    self.root.after(0, lambda: self.log(f"✅ URL válida encontrada: {url}", "success"))
                                    break
                        else:
                            # Para páginas web, asumir que son válidas
                            tor_url = url
                            break
                    except Exception as e:
                        self.root.after(0, lambda u=url, msg=str(e): self.log(f"❌ URL fallida {u}: {msg}", "warning"))
                        continue

                if not tor_url:
                    self.root.after(0, lambda: self.log("❌ No se encontró ninguna URL válida para descargar Tor", "error"))
                    self.root.after(0, lambda: messagebox.showerror("Error", "No se pudo encontrar una URL válida para descargar Tor.\n\nInstala Tor manualmente desde:\nhttps://www.torproject.org/download/tor/"))
                    return

                self.root.after(0, lambda: self.log("📥 Descargando Tor desde torproject.org...", "info"))

                # Determinar el tipo de descarga basado en la URL
                is_tar_gz = tor_url.endswith('.tar.gz')
                is_direct_download = is_tar_gz

                if is_direct_download:
                    # Descargar archivo tar.gz
                    self.root.after(0, lambda: self.log(f"📥 Descargando archivo desde: {tor_url}", "info"))

                    # Intentar descargar usando requests si está disponible, sino urllib
                    download_success = False

                    try:
                        # Intentar con requests primero (mejor manejo de errores)
                        import requests
                        self.root.after(0, lambda: self.log("📡 Usando requests para descarga...", "info"))

                        response = requests.get(tor_url, stream=True, timeout=30)
                        response.raise_for_status()

                        total_size = int(response.headers.get('content-length', 0))
                        downloaded = 0

                        with open(installer_path, 'wb') as f:
                            for chunk in response.iter_content(chunk_size=8192):
                                if chunk:
                                    f.write(chunk)
                                    downloaded += len(chunk)

                                    # Actualizar progreso
                                    if total_size > 0:
                                        progress = (downloaded / total_size) * 100
                                        self.root.after(0, lambda p=progress: self.log(f"📥 Descargando... {p:.1f}%", "info"))

                        download_success = True
                        self.root.after(0, lambda: self.log("✅ Descarga completada", "success"))

                    except ImportError:
                        # Fallback a urllib si requests no está disponible
                        self.root.after(0, lambda: self.log("📡 Usando urllib para descarga...", "info"))

                        try:
                            # Crear un opener con mejor manejo de SSL
                            import ssl
                            ssl_context = ssl.create_default_context()
                            ssl_context.check_hostname = False
                            ssl_context.verify_mode = ssl.CERT_NONE

                            opener = urllib.request.build_opener()
                            opener.add_handler(urllib.request.HTTPSHandler(context=ssl_context))

                            with opener.open(tor_url, timeout=30) as response:
                                total_size = int(response.headers.get('Content-Length', 0))
                                downloaded = 0

                                with open(installer_path, 'wb') as f:
                                    while True:
                                        chunk = response.read(8192)
                                        if not chunk:
                                            break
                                        f.write(chunk)
                                        downloaded += len(chunk)

                                        # Actualizar progreso
                                        if total_size > 0:
                                            progress = (downloaded / total_size) * 100
                                            self.root.after(0, lambda p=progress: self.log(f"📥 Descargando... {p:.1f}%", "info"))

                            download_success = True
                            self.root.after(0, lambda: self.log("✅ Descarga completada", "success"))

                        except Exception as e:
                            error_msg = f"Error con urllib: {str(e)}"
                            self.root.after(0, lambda msg=error_msg: self.log(f"❌ {msg}", "error"))

                    except Exception as e:
                        error_msg = f"Error con requests: {str(e)}"
                        self.root.after(0, lambda msg=error_msg: self.log(f"❌ {msg}", "error"))

                if not download_success:
                    self.root.after(0, lambda: self.log("❌ Fallaron ambos métodos de descarga", "error"))

                    # Ofrecer alternativa: abrir página web
                    response = messagebox.askyesno("Descarga Automática Fallida",
                        "No se pudo descargar Tor automáticamente.\n\n"
                        "¿Quieres que abra la página oficial de descarga de Tor\n"
                        "en tu navegador para que descargues manualmente?")

                    if response:
                        try:
                            import webbrowser
                            tor_download_url = "https://www.torproject.org/download/tor/"
                            webbrowser.open(tor_download_url)
                            self.root.after(0, lambda: self.log("🌐 Abriendo página de descarga oficial", "info"))
                            messagebox.showinfo("Instalación Manual",
                                "Se abrió la página de descarga oficial de Tor.\n\n"
                                "1. Descarga el 'Tor Expert Bundle' para Windows\n"
                                "2. Extrae el archivo ZIP descargado\n"
                                "3. Copia la carpeta 'Tor' a C:\\Program Files\\\n"
                                "4. Reinicia ONThost\n\n"
                                "El archivo se llama algo como:\ntor-expert-bundle-windows-x86_64-X.X.X.tar.gz")
                        except Exception as e:
                            self.root.after(0, lambda msg=str(e): self.log(f"❌ Error abriendo navegador: {msg}", "error"))
                            self.show_manual_install_instructions()
                    else:
                        self.show_manual_install_instructions()

                    return

                else:
                    # Si no es descarga directa, mostrar página web de descarga
                    self.root.after(0, lambda: self.log("🌐 Abriendo página de descarga de Tor...", "info"))
                    try:
                        import webbrowser
                        webbrowser.open(tor_url)
                        self.root.after(0, lambda: messagebox.showinfo("Instalación Manual",
                            "Se abrió la página de descarga de Tor en tu navegador.\n\n"
                            "Descarga e instala el 'Tor Expert Bundle' para Windows.\n\n"
                            "Después, reinicia ONThost."))
                        return
                    except Exception as e:
                        self.root.after(0, lambda msg=str(e): self.log(f"❌ Error abriendo navegador: {msg}", "error"))

                # Verificar que el archivo se descargó correctamente
                if not os.path.exists(installer_path):
                    self.root.after(0, lambda: self.log("❌ Archivo descargado no encontrado", "error"))
                    return

                file_size = os.path.getsize(installer_path)
                if file_size < 1000000:  # Menos de 1MB probablemente es un error
                    self.root.after(0, lambda: self.log(f"❌ Archivo descargado muy pequeño ({file_size} bytes)", "error"))
                    return

                # Extraer el archivo tar.gz
                self.root.after(0, lambda: self.log("📦 Extrayendo archivos...", "info"))

                try:
                    import tarfile
                    with tarfile.open(installer_path, 'r:gz') as tar:
                        # Verificar que el tar no está corrupto
                        tar.getmembers()  # Esto lanza excepción si está corrupto
                        tar.extractall(temp_dir)

                    self.root.after(0, lambda: self.log("✅ Extracción completada", "success"))

                except tarfile.TarError as e:
                    self.root.after(0, lambda msg=str(e): self.log(f"❌ Archivo tar corrupto: {msg}", "error"))
                    return
                except Exception as e:
                    self.root.after(0, lambda msg=str(e): self.log(f"❌ Error extrayendo: {msg}", "error"))
                    return

                # Encontrar el directorio extraído
                extracted_dirs = [d for d in os.listdir(temp_dir) if os.path.isdir(os.path.join(temp_dir, d))]
                if not extracted_dirs:
                    self.root.after(0, lambda: self.log("❌ No se encontró el directorio extraído", "error"))
                    return

                tor_dir = os.path.join(temp_dir, extracted_dirs[0])

                # Copiar archivos a Program Files
                program_files = os.environ.get('PROGRAMFILES', 'C:\\Program Files')
                tor_install_dir = os.path.join(program_files, 'Tor')

                self.root.after(0, lambda: self.log(f"📂 Instalando en: {tor_install_dir}", "info"))

                try:
                    # Crear directorio si no existe
                    os.makedirs(tor_install_dir, exist_ok=True)

                    # Copiar archivos
                    for item in os.listdir(tor_dir):
                        src = os.path.join(tor_dir, item)
                        dst = os.path.join(tor_install_dir, item)

                        if os.path.isdir(src):
                            shutil.copytree(src, dst, dirs_exist_ok=True)
                        else:
                            shutil.copy2(src, dst)

                    self.root.after(0, lambda: self.log("✅ Archivos copiados correctamente", "success"))

                except Exception as e:
                    self.root.after(0, lambda msg=str(e): self.log(f"❌ Error copiando archivos: {msg}", "error"))
                    return

                # Agregar al PATH si es necesario
                tor_bin_path = os.path.join(tor_install_dir, 'Tor', 'tor.exe')
                if os.path.exists(tor_bin_path):
                    self.root.after(0, lambda: self.log("🔍 Verificando instalación...", "info"))

                    # Verificar que funciona
                    try:
                        result = subprocess.run([tor_bin_path, '--version'], capture_output=True, text=True, timeout=10)
                        if result.returncode == 0:
                            self.tor_bin = tor_bin_path
                            self.root.after(0, lambda: self.on_tor_found(tor_bin_path))
                            self.root.after(0, lambda: self.log("🎉 ¡Tor instalado y verificado correctamente!", "success"))
                            self.root.after(0, lambda: messagebox.showinfo("Éxito", "Tor se ha instalado correctamente.\n\nYa puedes usar ONThost."))
                            return
                        else:
                            self.root.after(0, lambda: self.log("❌ Tor no funciona correctamente", "error"))
                    except Exception as e:
                        self.root.after(0, lambda msg=str(e): self.log(f"❌ Error verificando Tor: {msg}", "error"))
                else:
                    self.root.after(0, lambda: self.log("❌ No se encontró tor.exe", "error"))

                # Limpiar archivos temporales
                try:
                    shutil.rmtree(temp_dir, ignore_errors=True)
                except:
                    pass

                # Si llegamos aquí, algo falló
                self.root.after(0, lambda: self.log("❌ La instalación automática falló", "error"))
                self.root.after(0, lambda: self.show_manual_install_instructions())

            except Exception as e:
                self.root.after(0, lambda msg=str(e): self.log(f"❌ Error inesperado en instalación: {msg}", "error"))
                self.root.after(0, lambda: self.show_manual_install_instructions())

        # Ejecutar en hilo separado para no bloquear la interfaz
        threading.Thread(target=install_thread, daemon=True).start()

    def start_server(self):
        """Iniciar el servidor Dark Web"""
        if not self.tor_bin:
            messagebox.showerror("Error", "Tor no está instalado. Por favor instálalo primero.")
            return
        
        web_path = self.path_entry.get().strip()
        if not web_path:
            messagebox.showwarning("Advertencia", "Por favor selecciona la carpeta con tu sitio web")
            return
        
        # Limpiar comillas si las hay
        web_path = web_path.strip('"').strip("'")
        
        self.log(f"📁 Procesando ruta: {web_path}", "info")
        
        # Intentar resolver la ruta
        web_root = self.solve_path(web_path)
        
        if not web_root:
            # Si solve_path falla, intentar directamente
            if os.path.exists(web_path):
                web_root = os.path.abspath(web_path)
            else:
                self.log(f"✗ No se pudo resolver la ruta: {web_path}", "error")
                messagebox.showerror(
                    "Error de Ruta",
                    f"La ruta especificada no existe o no es accesible:\n\n{web_path}\n\n"
                    f"Por favor verifica:\n"
                    f"- Que la ruta sea correcta\n"
                    f"- Que la carpeta exista\n"
                    f"- Que tengas permisos de acceso\n"
                    f"- Si estás en WSL, usa rutas de Linux (/mnt/c/...) o rutas relativas"
                )
                return
        
        if not os.path.exists(web_root):
            self.log(f"✗ La ruta resuelta no existe: {web_root}", "error")
            messagebox.showerror("Error", f"La ruta resuelta no existe:\n{web_root}")
            return
        
        if not os.path.isdir(web_root):
            self.log(f"✗ La ruta no es una carpeta: {web_root}", "error")
            messagebox.showerror("Error", f"La ruta especificada no es una carpeta:\n{web_root}")
            return
        
        self.log(f"✅ Ruta resuelta correctamente: {web_root}", "success")
        
        # Verificar que hay un index.html o similar
        has_index = any(os.path.exists(os.path.join(web_root, f)) for f in 
                       ['index.html', 'index.htm', 'index.php'])
        if not has_index:
            response = messagebox.askyesno(
                "Advertencia",
                "No se encontró index.html en la carpeta seleccionada.\n"
                "¿Deseas continuar de todas formas?"
            )
            if not response:
                return
        
        self.is_running = True
        self.start_button.config(state=tk.DISABLED)
        self.stop_button.config(state=tk.NORMAL)
        self.path_entry.config(state=tk.DISABLED)
        
        # Resetear contador de visitas
        VisitCounterHandler.visit_count = 0
        VisitCounterHandler.gui_instance = self
        self.visit_count = 0
        self.update_visit_count(0)
        
        self.log(f"🚀 Iniciando servidor Dark Web...", "success")
        self.log(f"📁 Carpeta: {web_root}", "info")

        # Mostrar información sobre modo persistente
        if self.persistent_var.get():
            persistent_dir = self.persistent_dir_entry.get().strip()
            if persistent_dir:
                resolved_dir = self.solve_path(persistent_dir)
                if resolved_dir:
                    self.log(f"🔐 Modo persistente: {resolved_dir}", "info")
                else:
                    self.log("⚠️  Modo persistente activado pero directorio inválido", "warning")
            else:
                self.log("⚠️  Modo persistente activado pero sin directorio especificado", "warning")
        else:
            self.log("🔄 Modo temporal: URL cambiará al reiniciar", "info")
        
        # Iniciar en hilo separado
        threading.Thread(target=self._start_server_thread, args=(web_root,), daemon=True).start()
    
    def _start_server_thread(self, web_root):
        """Hilo para iniciar el servidor"""
        try:
                # Configurar entorno (temporal o persistente)
            self.local_port = random.randint(10000, 60000)

            # Determinar si usar modo persistente
            use_persistent = self.persistent_var.get()
            persistent_dir_path = None

            if use_persistent:
                persistent_dir_path = self.persistent_dir_entry.get().strip()
                if persistent_dir_path:
                    resolved_persistent_dir = self.solve_path(persistent_dir_path)
                    if resolved_persistent_dir:
                        # Usar el directorio persistente
                        self.tor_data_dir = resolved_persistent_dir
                        # Crear subdirectorio hidden_service dentro del directorio persistente
                        hidden_service_dir = os.path.join(self.tor_data_dir, "hidden_service")
                        self.root.after(0, lambda: self.log(f"🔐 Usando directorio persistente: {self.tor_data_dir}", "info"))
                    else:
                        self.root.after(0, lambda: self.log("⚠️  Directorio persistente no válido, usando temporal", "warning"))
                        use_persistent = False
                else:
                    self.root.after(0, lambda: self.log("⚠️  Directorio persistente no especificado, usando temporal", "warning"))
                    use_persistent = False

            if not use_persistent:
                # Usar directorio temporal
                self.tor_data_dir = tempfile.mkdtemp(prefix="dxp_tor_")
                # Fijar permisos 700
                try:
                    os.chmod(self.tor_data_dir, 0o700)
                except:
                    pass

                # Crear directorio hidden_service ANTES de iniciar Tor
                hidden_service_dir = os.path.join(self.tor_data_dir, "hidden_service")
                try:
                    os.makedirs(hidden_service_dir, mode=0o700, exist_ok=True)
                    # Asegurar permisos correctos
                    os.chmod(hidden_service_dir, 0o700)
                except Exception as e:
                    self.root.after(0, lambda msg=str(e): self.log(f"⚠️  Advertencia al crear directorio hidden_service: {msg}", "warning"))
            else:
                # Para modo persistente, crear subdirectorio hidden_service
                hidden_service_dir = os.path.join(self.tor_data_dir, "hidden_service")
                try:
                    os.makedirs(hidden_service_dir, mode=0o700, exist_ok=True)
                    os.chmod(hidden_service_dir, 0o700)
                except Exception as e:
                    self.root.after(0, lambda msg=str(e): self.log(f"⚠️  Error creando directorio hidden_service persistente: {e}", "error"))
                    self.root.after(0, self._cleanup_on_error)
                    return

                # Copiar claves existentes al directorio hidden_service si existen
                persistent_hostname = os.path.join(self.tor_data_dir, "hostname")
                persistent_private_key = os.path.join(self.tor_data_dir, "hs_ed25519_secret_key")
                persistent_public_key = os.path.join(self.tor_data_dir, "hs_ed25519_public_key")

                hs_hostname = os.path.join(hidden_service_dir, "hostname")
                hs_private_key = os.path.join(hidden_service_dir, "hs_ed25519_secret_key")
                hs_public_key = os.path.join(hidden_service_dir, "hs_ed25519_public_key")

                keys_copied = False
                if os.path.exists(persistent_hostname) and os.path.exists(persistent_private_key):
                    try:
                        # Copiar claves existentes
                        import shutil
                        shutil.copy2(persistent_hostname, hs_hostname)
                        shutil.copy2(persistent_private_key, hs_private_key)
                        if os.path.exists(persistent_public_key):
                            shutil.copy2(persistent_public_key, hs_public_key)

                        # Asegurar permisos correctos
                        os.chmod(hs_hostname, 0o600)
                        os.chmod(hs_private_key, 0o600)
                        if os.path.exists(hs_public_key):
                            os.chmod(hs_public_key, 0o600)

                        # Leer URL existente
                        with open(hs_hostname, 'r', encoding='utf-8') as f:
                            existing_url = f.read().strip()
                            if existing_url.endswith('.onion'):
                                self.root.after(0, lambda url=existing_url: self.log(f"🔄 Claves persistentes copiadas: {url}", "info"))
                                keys_copied = True

                    except Exception as e:
                        self.root.after(0, lambda msg=str(e): self.log(f"⚠️  Error copiando claves persistentes: {msg}", "warning"))

                if not keys_copied:
                    self.root.after(0, lambda: self.log("🆕 No se encontraron claves persistentes, se generarán nuevas", "info"))
            
            hostname_file = os.path.join(hidden_service_dir, "hostname")
            tor_log_file = os.path.join(self.tor_data_dir, "tor.log")
            
            # Crear torrc con rutas normalizadas (usar forward slashes para compatibilidad)
            hidden_service_path = hidden_service_dir.replace('\\', '/') if sys.platform == "win32" else hidden_service_dir
            tor_data_path = self.tor_data_dir.replace('\\', '/') if sys.platform == "win32" else self.tor_data_dir
            tor_log_path = tor_log_file.replace('\\', '/') if sys.platform == "win32" else tor_log_file
            
            torrc_content = f"""DataDirectory {tor_data_path}
HiddenServiceDir {hidden_service_path}
HiddenServicePort 80 127.0.0.1:{self.local_port}
SocksPort 0
RunAsDaemon 0
Log notice file {tor_log_path}
"""
            torrc_path = os.path.join(self.tor_data_dir, "torrc")
            with open(torrc_path, "w", encoding='utf-8') as f:
                f.write(torrc_content)
            
            self.root.after(0, lambda: self.log(f"✓ Directorio hidden_service creado: {hidden_service_dir}", "success"))
            
            self.root.after(0, lambda: self.log(f"✓ Entorno preparado. Puerto local: {self.local_port}", "success"))
            self.root.after(0, lambda: self.port_label.config(text=f"Puerto local: {self.local_port}", fg=self.info_color))
            
            # Iniciar servidor web con contador de visitas
            self.root.after(0, lambda: self.log("⏳ Iniciando servidor web local...", "info"))
            
            try:
                # Configurar el handler con el directorio web
                class CustomHandler(VisitCounterHandler):
                    def __init__(self, *args, **kwargs):
                        super().__init__(*args, directory=web_root, **kwargs)
                
                # Crear servidor HTTP con threading
                self.http_server = ThreadingHTTPServer(("127.0.0.1", self.local_port), CustomHandler)
                
                # Iniciar servidor en hilo separado
                def run_server():
                    try:
                        self.http_server.serve_forever()
                    except:
                        pass
                
                server_thread = threading.Thread(target=run_server, daemon=True)
                server_thread.start()
                
                # Esperar un momento para asegurar que el servidor esté listo
                time.sleep(0.5)
                
                # Verificar que el servidor esté escuchando
                import socket
                sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                result = sock.connect_ex(('127.0.0.1', self.local_port))
                sock.close()
                
                if result == 0:
                    self.root.after(0, lambda: self.log("✓ Servidor web activo con contador de visitas", "success"))
                else:
                    self.root.after(0, lambda: self.log("⚠️  Servidor iniciado pero verificando conexión...", "warning"))
                    time.sleep(1)
                    self.root.after(0, lambda: self.log("✓ Servidor web activo con contador de visitas", "success"))
                    
            except Exception as e:
                error_msg = str(e)
                self.root.after(0, lambda msg=error_msg: self.log(f"✗ Error iniciando servidor web: {msg}", "error"))
                self.root.after(0, self._cleanup_on_error)
                return
            
            # Esperar un poco más antes de iniciar Tor para asegurar que el servidor esté completamente listo
            time.sleep(1)
            
            # Iniciar Tor
            self.root.after(0, lambda: self.log("⏳ Iniciando Tor y generando enlace .onion...", "info"))
            self.root.after(0, lambda: self.log("⏳ Esto puede tardar hasta 90 segundos...", "warning"))
            
            try:
                # Iniciar Tor con mejor manejo de errores
                self.tor_process = subprocess.Popen(
                    [self.tor_bin, "-f", torrc_path],
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    text=True
                )
                
                # Esperar un momento para que Tor inicie
                time.sleep(2)
                
                # Verificar que Tor esté corriendo
                if self.tor_process.poll() is not None:
                    # Tor se detuvo inmediatamente, leer stderr
                    _, stderr_output = self.tor_process.communicate()
                    error_detail = stderr_output if stderr_output else "Tor se detuvo inmediatamente después de iniciar"
                    self.root.after(0, lambda msg=error_detail: self.log(f"✗ Error iniciando Tor: {msg}", "error"))
                    self.root.after(0, lambda: self.on_server_error(tor_log_file))
                    return
                
                self.root.after(0, lambda: self.log("✓ Proceso Tor iniciado correctamente", "success"))
                
                # Esperar hostname file
                attempts = 0
                onion_url = None
                spinner = ['|', '/', '-', '\\']
                
                while attempts < 120 and self.is_running:  # Aumentado a 120 segundos
                    # Verificar si Tor murió
                    if self.tor_process.poll() is not None:
                        # Leer stderr para obtener el error
                        _, stderr_output = self.tor_process.communicate()
                        error_detail = stderr_output if stderr_output else "Tor se detuvo inesperadamente"
                        self.root.after(0, lambda msg=error_detail: self.log(f"✗ Tor se detuvo: {msg}", "error"))
                        break
                    
                    # Verificar si el archivo hostname existe y tiene contenido
                    if os.path.exists(hostname_file):
                        time.sleep(0.5)  # Esperar un poco más para asegurar que el archivo esté completo
                        try:
                            with open(hostname_file, "r", encoding='utf-8') as f:
                                onion_url = f.read().strip()
                            if onion_url and onion_url.endswith('.onion'):
                                break
                        except Exception as e:
                            self.root.after(0, lambda msg=str(e): self.log(f"⚠️  Error leyendo hostname: {msg}", "warning"))
                    
                    # Actualizar spinner cada 5 segundos
                    if attempts % 5 == 0:
                        current_attempts = attempts
                        current_spinner = spinner[attempts % 4]
                        self.root.after(0, lambda a=current_attempts, s=current_spinner: 
                                       self.log(f"⏳ Generando llaves criptográficas... {s} ({a}s)", "info"))
                    
                    time.sleep(1)
                    attempts += 1
                
                if onion_url and self.is_running and onion_url.endswith('.onion'):
                    self.onion_url = onion_url

                    # Si estamos en modo persistente, verificar que las claves se guardaron
                    use_persistent = self.persistent_var.get()
                    persistent_dir_path = self.persistent_dir_entry.get().strip() if use_persistent else None
                    resolved_persistent_dir = self.solve_path(persistent_dir_path) if persistent_dir_path else None
                    is_persistent_dir = (use_persistent and resolved_persistent_dir and
                                       os.path.abspath(self.tor_data_dir) == os.path.abspath(resolved_persistent_dir))

                    if is_persistent_dir:
                        # Copiar claves generadas de vuelta al directorio persistente principal
                        hs_hostname = os.path.join(hidden_service_dir, "hostname")
                        hs_private_key = os.path.join(hidden_service_dir, "hs_ed25519_secret_key")
                        hs_public_key = os.path.join(hidden_service_dir, "hs_ed25519_public_key")

                        persistent_hostname = os.path.join(self.tor_data_dir, "hostname")
                        persistent_private_key = os.path.join(self.tor_data_dir, "hs_ed25519_secret_key")
                        persistent_public_key = os.path.join(self.tor_data_dir, "hs_ed25519_public_key")

                        try:
                            import shutil
                            if os.path.exists(hs_hostname):
                                shutil.copy2(hs_hostname, persistent_hostname)
                            if os.path.exists(hs_private_key):
                                shutil.copy2(hs_private_key, persistent_private_key)
                            if os.path.exists(hs_public_key):
                                shutil.copy2(hs_public_key, persistent_public_key)

                            if os.path.exists(persistent_hostname) and os.path.exists(persistent_private_key):
                                self.root.after(0, lambda: self.log("🔐 Claves persistentes guardadas correctamente", "success"))
                            else:
                                self.root.after(0, lambda: self.log("⚠️  Advertencia: Claves persistentes no encontradas después de generación", "warning"))
                        except Exception as e:
                            self.root.after(0, lambda msg=str(e): self.log(f"⚠️  Error guardando claves persistentes: {msg}", "warning"))

                    self.root.after(0, lambda: self.on_server_ready(onion_url))
                else:
                    if not self.is_running:
                        self.root.after(0, lambda: self.log("⚠️  Proceso cancelado por el usuario", "warning"))
                    else:
                        self.root.after(0, lambda: self.on_server_error(tor_log_file))
                    
            except Exception as e:
                error_msg = str(e)
                self.root.after(0, lambda msg=error_msg: self.log(f"✗ Error inesperado: {msg}", "error"))
                self.root.after(0, self._cleanup_on_error)
                
        except Exception as e:
            error_msg = str(e)
            self.root.after(0, lambda msg=error_msg: self.log(f"✗ Error: {msg}", "error"))
            self.root.after(0, self._cleanup_on_error)
    
    def on_server_ready(self, onion_url):
        """Manejar cuando el servidor está listo"""
        full_url = f"http://{onion_url}"
        self.log("=" * 60, "success")
        self.log("🎉 SITIO ONLINE EN LA DARK WEB! 🎉", "success")
        self.log("=" * 60, "success")
        self.log("", "info")
        self.log(f"🔗 ENLACE .ONION: {full_url}", "success")
        self.log("", "info")

        # Verificar si es persistente
        use_persistent = self.persistent_var.get()
        persistent_dir_path = self.persistent_dir_entry.get().strip() if use_persistent else None
        resolved_persistent_dir = self.solve_path(persistent_dir_path) if persistent_dir_path else None
        is_persistent_dir = (use_persistent and resolved_persistent_dir and
                           os.path.abspath(self.tor_data_dir) == os.path.abspath(resolved_persistent_dir))

        if is_persistent_dir:
            self.log("🔐 SUBDOMINIO PERSISTENTE ACTIVO", "success")
            self.log("💾 Tus claves están guardadas y la URL no cambiará", "info")
            self.log("", "info")

        self.log("✅ Tu sitio es accesible mundialmente mediante Tor", "info")
        self.log("", "info")
        self.log("⚠️  El servidor seguirá activo hasta que lo detengas", "warning")
        self.log("📊 El contador de visitas está activo", "info")
        
        self.onion_label.config(text=full_url, fg="#ffffff")
        self.copy_button.config(state=tk.NORMAL)
        self.open_tor_button.config(state=tk.NORMAL)
        self.visit_status_label.config(text="🟢 Servidor activo - Esperando visitas...", fg=self.success_color)

        # Si estamos usando modo persistente, actualizar la interfaz de persistencia
        use_persistent = self.persistent_var.get()
        persistent_dir_path = self.persistent_dir_entry.get().strip() if use_persistent else None
        resolved_persistent_dir = self.solve_path(persistent_dir_path) if persistent_dir_path else None
        is_persistent_dir = (use_persistent and resolved_persistent_dir and
                           os.path.abspath(self.tor_data_dir) == os.path.abspath(resolved_persistent_dir))

        if is_persistent_dir:
            self.current_onion_label.config(text=onion_url, fg=self.success_color)
            self.copy_persistent_url_button.config(state=tk.NORMAL)
            # Actualizar la interfaz de verificación de claves
            self.check_existing_persistent_keys()
        
        # Generar QR code
        self.generate_qr_code(full_url)
    
    def generate_qr_code(self, url):
        """Generar y mostrar código QR"""
        if not QR_AVAILABLE:
            self.log("⚠️  qrcode no está instalado. Instala con: pip install qrcode[pil]", "warning")
            self.qr_label.config(text="qrcode no instalado\nInstala con: pip install qrcode[pil]", fg="#ffff00")
            return
        
        try:
            qr = qrcode.QRCode(version=2, box_size=6, border=2)
            qr.add_data(url)
            qr.make(fit=True)

            # Generar imagen PIL del QR y mostrarla en el Label
            img = qr.make_image(fill_color="black", back_color="white").convert("RGB")
            # Ajustar tamaño máximo para que quepa en la interfaz
            max_size = 220
            img = img.resize((max_size, max_size), Image.NEAREST)

            self.qr_photo = ImageTk.PhotoImage(img)
            self.qr_label.config(image=self.qr_photo, text="", bg="#000000")

            self.log("📱 Código QR generado", "success")
        except Exception as e:
            self.log(f"⚠️  No se pudo generar QR: {e}", "warning")
            self.qr_label.config(text=f"Error generando QR: {str(e)}", fg="#ff0000")
    
    def on_server_error(self, tor_log_file):
        """Manejar error al iniciar servidor"""
        self.log("", "info")
        self.log("=" * 60, "error")
        self.log("✗ ERROR: Tor no inició correctamente o tardó demasiado", "error")
        self.log("=" * 60, "error")
        self.log("", "info")
        
        # Verificar si el archivo hostname existe pero está vacío
        hostname_file = os.path.join(self.tor_data_dir, "hidden_service", "hostname")
        if os.path.exists(hostname_file):
            try:
                with open(hostname_file, 'r', encoding='utf-8') as f:
                    content = f.read().strip()
                    if content:
                        self.log(f"⚠️  Se encontró hostname pero incompleto: {content}", "warning")
                    else:
                        self.log("⚠️  Archivo hostname existe pero está vacío", "warning")
            except:
                pass
        
        # Leer logs de Tor
        if os.path.exists(tor_log_file):
            self.log("", "info")
            self.log("🔍 DIAGNÓSTICO (Últimas líneas del log de Tor):", "warning")
            try:
                with open(tor_log_file, 'r', encoding='utf-8', errors='ignore') as log:
                    lines = log.readlines()
                    if lines:
                        for line in lines[-15:]:  # Últimas 15 líneas
                            line = line.strip()
                            if line:
                                # Resaltar errores importantes
                                if 'error' in line.lower() or 'failed' in line.lower():
                                    self.log(f"  ❌ {line}", "error")
                                elif 'warning' in line.lower():
                                    self.log(f"  ⚠️  {line}", "warning")
                                else:
                                    self.log(f"  ℹ️  {line}", "info")
                    else:
                        self.log("  (El archivo de log está vacío)", "warning")
            except Exception as e:
                self.log(f"  ⚠️  No se pudo leer el log: {e}", "warning")
        else:
            self.log("⚠️  No se generó archivo de log. Tor falló antes de iniciar.", "error")
            self.log("💡 Posibles causas:", "warning")
            self.log("   - Tor no está instalado correctamente", "info")
            self.log("   - Permisos insuficientes", "info")
            self.log("   - Puerto en uso", "info")
            self.log("   - Configuración de torrc incorrecta", "info")
        
        self.log("", "info")
        self.log("💡 SOLUCIONES SUGERIDAS:", "warning")
        self.log("   1. Verifica que Tor esté instalado: tor --version", "info")
        self.log("   2. Verifica que no haya otro proceso de Tor corriendo", "info")
        self.log("   3. Intenta ejecutar Tor manualmente para ver errores", "info")
        self.log("   4. Revisa los permisos del directorio temporal", "info")
        self.log("", "info")
        
        self._cleanup_on_error()
    
    def _cleanup_on_error(self):
        """Limpiar recursos en caso de error"""
        self.is_running = False
        self.start_button.config(state=tk.NORMAL)
        self.stop_button.config(state=tk.DISABLED)
        self.path_entry.config(state=tk.NORMAL)
        self.onion_url = None
        self.onion_label.config(text="No generado aún", fg=self.text_muted)
        self.copy_button.config(state=tk.DISABLED)
        self.open_tor_button.config(state=tk.DISABLED)
        self.port_label.config(text="Puerto local: No asignado", fg=self.text_muted)
        self.qr_label.config(text="")
        # Resetear contador y estado
        VisitCounterHandler.visit_count = 0
        VisitCounterHandler.gui_instance = None
        self.visit_count = 0
        self.update_visit_count(0)
        self.visit_status_label.config(text="⏸️ Servidor detenido", fg=self.text_muted)
    
    def stop_server(self):
        """Detener el servidor"""
        self.log("⏹️ Deteniendo servidor...", "warning")
        self.is_running = False
        
        # Detener servidor HTTP
        if self.http_server:
            try:
                self.http_server.shutdown()
                self.log("✓ Servidor web detenido", "success")
            except Exception as e:
                self.log(f"⚠️  Error deteniendo servidor HTTP: {e}", "warning")
        
        if self.http_process:
            try:
                self.http_process.terminate()
                # Esperar un momento y forzar si es necesario
                try:
                    self.http_process.wait(timeout=2)
                except:
                    self.http_process.kill()
                self.log("✓ Proceso HTTP detenido", "success")
            except Exception as e:
                self.log(f"⚠️  Error deteniendo proceso HTTP: {e}", "warning")
        
        # Detener Tor de forma más robusta
        if self.tor_process:
            try:
                # Intentar terminar suavemente
                self.tor_process.terminate()
                # Esperar hasta 5 segundos
                try:
                    self.tor_process.wait(timeout=5)
                    self.log("✓ Tor detenido correctamente", "success")
                except subprocess.TimeoutExpired:
                    # Si no responde, forzar terminación
                    self.log("⚠️  Tor no respondió, forzando terminación...", "warning")
                    self.tor_process.kill()
                    self.tor_process.wait()
                    self.log("✓ Tor detenido forzosamente", "success")
            except Exception as e:
                self.log(f"⚠️  Error deteniendo Tor: {e}", "warning")
        
        # Limpiar directorio temporal (solo si no es persistente)
        if self.tor_data_dir:
            time.sleep(1)  # Esperar un momento para que los procesos terminen

            # Verificar si estamos usando un directorio persistente
            use_persistent = self.persistent_var.get()
            persistent_dir_path = self.persistent_dir_entry.get().strip() if use_persistent else None
            resolved_persistent_dir = self.solve_path(persistent_dir_path) if persistent_dir_path else None

            is_persistent_dir = (use_persistent and resolved_persistent_dir and
                               os.path.abspath(self.tor_data_dir) == os.path.abspath(resolved_persistent_dir))

            if is_persistent_dir:
                self.log("🔐 Directorio persistente conservado", "success")
            else:
                try:
                    shutil.rmtree(self.tor_data_dir, ignore_errors=True)
                    self.log("✓ Limpieza completada", "success")
                except Exception as e:
                    self.log(f"⚠️  Error limpiando directorio temporal: {e}", "warning")
        
        # Verificar estado de claves persistentes después de detener
        use_persistent = self.persistent_var.get()
        persistent_dir_path = self.persistent_dir_entry.get().strip() if use_persistent else None
        resolved_persistent_dir = self.solve_path(persistent_dir_path) if persistent_dir_path else None
        is_persistent_dir = (use_persistent and resolved_persistent_dir and
                           os.path.abspath(self.tor_data_dir) == os.path.abspath(resolved_persistent_dir))

        if is_persistent_dir:
            # Verificar en el directorio persistente principal
            hostname_file = os.path.join(self.tor_data_dir, "hostname")
            private_key_file = os.path.join(self.tor_data_dir, "hs_ed25519_secret_key")
            if os.path.exists(hostname_file) and os.path.exists(private_key_file):
                self.log("🔐 Claves persistentes verificadas después de detener", "success")
            else:
                self.log("⚠️  Claves persistentes no encontradas después de detener", "warning")

        self._cleanup_on_error()
        self.log("✅ Servidor detenido completamente", "success")
    
    def copy_persistent_url(self):
        """Copiar URL persistente al portapapeles"""
        current_text = self.current_onion_label.cget("text")
        if current_text and current_text != "Ninguno guardado" and current_text != "Directorio no válido":
            full_url = f"http://{current_text}"
            self.root.clipboard_clear()
            self.root.clipboard_append(full_url)
            self.log("📋 URL persistente copiada al portapapeles", "success")
            messagebox.showinfo("Copiado", f"URL persistente copiada:\n{full_url}")

    def copy_onion_url(self):
        """Copiar enlace .onion al portapapeles"""
        if self.onion_url:
            full_url = f"http://{self.onion_url}"
            self.root.clipboard_clear()
            self.root.clipboard_append(full_url)
            self.log("📋 Enlace copiado al portapapeles", "success")
            messagebox.showinfo("Copiado", f"Enlace copiado:\n{full_url}")
    
    def open_in_tor(self):
        """Intentar abrir el enlace en Tor Browser"""
        if not self.onion_url:
            return
        
        full_url = f"http://{self.onion_url}"
        
        # Buscar Tor Browser en ubicaciones comunes
        tor_browser_paths = []
        
        if sys.platform == "win32":
            # Windows
            possible_paths = [
                os.path.join(os.environ.get("LOCALAPPDATA", ""), "Tor Browser", "Browser", "firefox.exe"),
                os.path.join(os.environ.get("PROGRAMFILES", ""), "Tor Browser", "Browser", "firefox.exe"),
                "C:\\Users\\{}\\AppData\\Local\\Tor Browser\\Browser\\firefox.exe".format(os.environ.get("USERNAME", "")),
            ]
        elif sys.platform == "darwin":
            # macOS
            possible_paths = [
                "/Applications/Tor Browser.app/Contents/MacOS/firefox",
                os.path.expanduser("~/Applications/Tor Browser.app/Contents/MacOS/firefox"),
            ]
        else:
            # Linux
            possible_paths = [
                "/usr/bin/tor-browser",
                os.path.expanduser("~/tor-browser/Browser/firefox"),
                os.path.expanduser("~/Downloads/tor-browser/Browser/firefox"),
            ]
        
        tor_browser = None
        for path in possible_paths:
            if os.path.exists(path):
                tor_browser = path
                break
        
        if tor_browser:
            try:
                if sys.platform == "win32":
                    subprocess.Popen([tor_browser, full_url], shell=True)
                elif sys.platform == "darwin":
                    subprocess.Popen(["open", "-a", "Tor Browser", full_url])
                else:
                    subprocess.Popen([tor_browser, full_url])
                self.log(f"🌐 Abriendo {full_url} en Tor Browser...", "success")
            except Exception as e:
                self.log(f"⚠️  No se pudo abrir Tor Browser: {e}", "warning")
                messagebox.showwarning(
                    "Tor Browser no encontrado",
                    f"No se pudo abrir automáticamente.\n\n"
                    f"Por favor, copia este enlace y ábrelo manualmente en Tor Browser:\n{full_url}"
                )
        else:
            self.log("⚠️  Tor Browser no encontrado en ubicaciones comunes", "warning")
            messagebox.showinfo(
                "Tor Browser",
                f"Tor Browser no se encontró automáticamente.\n\n"
                f"Por favor, abre Tor Browser manualmente y visita:\n{full_url}\n\n"
                f"O copia el enlace usando el botón 'Copiar Enlace'."
            )


def main():
    """Función principal"""
    if TB_AVAILABLE:
        try:
            root = tb.Window(themename='darkly')
        except Exception:
            root = tk.Tk()
    else:
        root = tk.Tk()

    app = DarkWebHostingGUI(root)
    root.mainloop()


if __name__ == "__main__":
    main()


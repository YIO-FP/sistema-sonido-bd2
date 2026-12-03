"""Crea (o restablece) un usuario administrador de forma segura. Uso:  python crear_admin.py
La contraseña se pide por teclado, nunca queda escrita en el código ni en el historial."""
import getpass
import sys

from werkzeug.security import generate_password_hash

import db

db.iniciar_bd()
usuario = input("Usuario administrador: ").strip().lower()
clave = getpass.getpass("Contraseña (mínimo 10 caracteres): ")
if not usuario or len(clave) < 10:
    sys.exit("Usuario obligatorio y contraseña de al menos 10 caracteres.")
if clave != getpass.getpass("Repite la contraseña: "):
    sys.exit("Las contraseñas no coinciden.")
con = db.conectar()
con.execute("""INSERT INTO usuarios (usuario, clave_hash, rol) VALUES (?, ?, 'admin')
    ON CONFLICT(usuario) DO UPDATE SET clave_hash = excluded.clave_hash, rol = 'admin', activo = 1""",
            (usuario, generate_password_hash(clave)))
con.commit()
print(f"Listo: '{usuario}' ya puede entrar en /admin")

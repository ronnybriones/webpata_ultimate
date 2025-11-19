from flask import Flask, render_template, request, redirect, session, jsonify, send_file, url_for
from flask_mysqldb import MySQL
import qrcode
import io
import base64
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas
import MySQLdb
from datetime import datetime, timedelta
import os
import io
import base64
import cv2
import numpy as np
import face_recognition

app = Flask(__name__)
app.secret_key = 'secreto'
app.permanent_session_lifetime = timedelta(days=1)

app.config["MYSQL_HOST"] = os.getenv("MYSQLHOST")
app.config["MYSQL_USER"] = os.getenv("MYSQLUSER")
app.config["MYSQL_PASSWORD"] = os.getenv("MYSQLPASSWORD")
app.config["MYSQL_DB"] = os.getenv("MYSQLDATABASE")
app.config["MYSQL_PORT"] = int(os.getenv("MYSQLPORT"))

'''
app.config['MYSQL_HOST'] = 'localhost'
app.config['MYSQL_USER'] = 'root'
app.config['MYSQL_PASSWORD'] = 'Ronny2003'
app.config['MYSQL_DB'] = 'payta'
'''
mysql = MySQL(app)

@app.route('/', methods=['GET'])
def mostrar_login():
    return render_template('login.html')

@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('mostrar_login'))

@app.route('/registro')
def registro():
    return render_template('registro.html')

@app.route('/registrar', methods=['POST'])
def registrar():
    datos = request.json
    cur = mysql.connection.cursor()
    try:
        # Procesar imagen si existe
        rostro_encoding = None
        if datos.get('rostro'):
            img_b64 = datos['rostro']
            if ',' in img_b64:
                _, img_b64 = img_b64.split(',', 1)
            img_bytes = base64.b64decode(img_b64)
            nparr = np.frombuffer(img_bytes, np.uint8)
            img = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
            rgb = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
            
            encodings = face_recognition.face_encodings(rgb)
            if encodings:
                rostro_encoding = encodings[0].tobytes()

        # Insertar usuario con rostro si existe
        if rostro_encoding:
            cur.execute("""
                INSERT INTO usuarios (nombre, apellido, edad, discapacidad, email, password, rostro)
                VALUES (%s, %s, %s, %s, %s, %s, %s)
            """, (
                datos['nombre'],
                datos['apellido'],
                datos['edad'],
                datos['discapacidad'],
                datos['email'],
                datos['password'],
                rostro_encoding
            ))
        else:
            cur.execute("""
                INSERT INTO usuarios (nombre, apellido, edad, discapacidad, email, password)
                VALUES (%s, %s, %s, %s, %s, %s)
            """, (
                datos['nombre'],
                datos['apellido'],
                datos['edad'],
                datos['discapacidad'],
                datos['email'],
                datos['password']
            ))
            
        mysql.connection.commit()
        return jsonify({"success": True, "message": "Usuario registrado correctamente"})
    except Exception as e:
        print("Error al registrar usuario:", e)
        return jsonify({"success": False, "message": "Error al registrar el usuario"}), 500
    finally:
        cur.close()

@app.route('/registrar_rostro', methods=['POST'])
def registrar_rostro():
    # Determinar id de usuario: desde sesión o por email enviado en la petición
    user_id = None
    if 'usuario' in session:
        user_id = session['usuario']['id']
    else:
        if request.is_json:
            email = request.get_json().get('email')
        else:
            email = request.form.get('email')
        if not email:
            return jsonify({"success": False, "message": "Usuario no autenticado y no se proporcionó email"}), 401
        cur = mysql.connection.cursor()
        cur.execute("SELECT id FROM usuarios WHERE email = %s", (email,))
        row = cur.fetchone()
        cur.close()
        if not row:
            return jsonify({"success": False, "message": "No se encontró usuario con ese email"}), 404
        user_id = row[0]

    # aceptar JSON { "image": "data:image/png;base64,..." } o form field 'image'
    img_b64 = None
    if request.is_json:
        img_b64 = request.get_json().get('image')
    else:
        img_b64 = request.form.get('image')

    if not img_b64:
        return jsonify({"success": False, "message": "No se proporcionó imagen"}), 400

    try:
        if ',' in img_b64:
            _, img_b64 = img_b64.split(',', 1)
        img_bytes = base64.b64decode(img_b64)
        nparr = np.frombuffer(img_bytes, np.uint8)
        img = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
        rgb = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)

        encodings = face_recognition.face_encodings(rgb)
        if not encodings:
            return jsonify({"success": False, "message": "No se detectó rostro en la imagen"}), 400

        encoding = encodings[0]
        encoding_bytes = encoding.tobytes()

        cur = mysql.connection.cursor()
        cur.execute("UPDATE usuarios SET rostro = %s WHERE id = %s", (encoding_bytes, user_id))
        mysql.connection.commit()
        cur.close()

        return jsonify({"success": True, "message": "Rostro registrado correctamente"})
    except Exception as e:
        print("registrar_rostro error:", e)
        return jsonify({"success": False, "message": "Error procesando imagen"}), 500

@app.route('/get_user_id', methods=['POST'])
def get_user_id():
    datos = request.json or {}
    email = datos.get('email')
    if not email:
        return jsonify({"success": False, "message": "Se requiere email"}), 400
    cur = mysql.connection.cursor()
    try:
        cur.execute("SELECT id FROM usuarios WHERE email = %s", (email,))
        row = cur.fetchone()
        if not row:
            return jsonify({"success": False, "message": "Usuario no encontrado"}), 404
        return jsonify({"success": True, "id": row[0]})
    finally:
        cur.close()

@app.route('/verificar_rostro', methods=['POST'])
def verificar_rostro():
    datos = request.json or {}
    img_b64 = datos.get('image')
    if not img_b64:
        return jsonify({"success": False, "message": "No se proporcionó imagen"}), 400

    user_id = None
    if 'usuario' in session:
        user_id = session['usuario'].get('id')
    else:
        user_id = datos.get('user_id')

    try:
        if ',' in img_b64:
            _, img_b64 = img_b64.split(',', 1)
        img_bytes = base64.b64decode(img_b64)
        nparr = np.frombuffer(img_bytes, np.uint8)
        img = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
        rgb = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)

        encodings = face_recognition.face_encodings(rgb)
        if not encodings:
            return jsonify({"success": False, "message": "No se detectó rostro en la imagen"}), 400

        probe_encoding = encodings[0]

        cur = mysql.connection.cursor()
        if user_id:
            # obtener todos los campos necesarios para la sesión
            cur.execute("SELECT rostro, nombre, apellido, edad, discapacidad, email FROM usuarios WHERE id = %s", (user_id,))
            row = cur.fetchone()
            cur.close()
            if not row or not row[0]:
                return jsonify({"success": False, "message": "No hay rostro registrado para este usuario"}), 404

            stored_blob = row[0]
            try:
                stored_encoding = np.frombuffer(stored_blob, dtype=np.float64)
            except Exception:
                return jsonify({"success": False, "message": "Formato de rostro almacenado inválido"}), 500

            distances = face_recognition.face_distance([stored_encoding], probe_encoding)
            distance = float(distances[0])
            matched = distance <= 0.45  # umbral ajustable
            if matched:
                # establecer sesión con todos los campos usados en plantillas
                session['usuario'] = {
                    'id': int(user_id),
                    'nombre': row[1],
                    'apellido': row[2],
                    'edad': row[3],
                    'discapacidad': row[4],
                    'email': row[5],
                }
            return jsonify({"success": True, "matched": matched, "distance": distance})
        else:
            # búsqueda entre todos los usuarios con rostro; traer todos los campos
            cur.execute("SELECT id, rostro, nombre, apellido, edad, discapacidad, email FROM usuarios WHERE rostro IS NOT NULL")
            rows = cur.fetchall()
            cur.close()
            if not rows:
                return jsonify({"success": False, "message": "No hay rostros registrados en el sistema"}), 404

            best_id = None
            best_name = None
            best_apellido = None
            best_edad = None
            best_discapacidad = None
            best_email = None
            best_dist = None

            for r in rows:
                uid, blob, nombre, apellido, edad, discapacidad, email = r
                try:
                    stored_encoding = np.frombuffer(blob, dtype=np.float64)
                except Exception:
                    continue
                distances = face_recognition.face_distance([stored_encoding], probe_encoding)
                dist = float(distances[0])
                if best_dist is None or dist < best_dist:
                    best_dist = dist
                    best_id = uid
                    best_name = nombre
                    best_apellido = apellido
                    best_edad = edad
                    best_discapacidad = discapacidad
                    best_email = email

            if best_dist is not None and best_dist <= 0.45:
                session['usuario'] = {
                    'id': int(best_id),
                    'nombre': best_name,
                    'apellido': best_apellido,
                    'edad': best_edad,
                    'discapacidad': best_discapacidad,
                    'email': best_email,
                }
                return jsonify({"success": True, "matched": True, "user_id": int(best_id), "distance": float(best_dist)})
            else:
                return jsonify({"success": True, "matched": False, "distance": None})
    except Exception as e:
        print("verificar_rostro error:", e)
        return jsonify({"success": False, "message": "Error procesando imagen"}), 500

@app.route("/validar_captura_rostro", methods=["POST"])
def validar_captura_rostro():
    datos = request.json or {}
    img_b64 = datos.get("image")

    if not img_b64:
        return jsonify({"success": False, "message": "No se recibió imagen"}), 400

    try:
        # Quitar encabezado base64
        if "," in img_b64:
            img_b64 = img_b64.split(",", 1)[1]

        img_bytes = base64.b64decode(img_b64)
        nparr = np.frombuffer(img_bytes, np.uint8)
        img = cv2.imdecode(nparr, cv2.IMREAD_COLOR)

        rgb = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)

        encodings = face_recognition.face_encodings(rgb)

        # No vamos a guardar ni comparar — solo validar si hay rostro
        if not encodings:
            return jsonify({
                "success": False,
                "message": "No se detectó ningún rostro en la imagen"
            })

        return jsonify({
            "success": True,
            "message": "Rostro detectado correctamente"
        })

    except Exception as e:
        print("Error en validar_captura_rostro:", e)
        return jsonify({"success": False, "message": "Error procesando imagen"}), 500


@app.route('/info-usuario', methods=['POST'])
def info_usuario():
    datos = request.json
    email = datos.get('email')
    password = datos.get('password')

    if not email or not password:
        return jsonify({"success": False, "message": "Por favor, ingrese todos los campos."}), 400

    cur = mysql.connection.cursor()
    cur.execute("SELECT id, nombre, apellido, edad, discapacidad, email, password FROM usuarios WHERE email = %s", (email,))
    user = cur.fetchone()

    if not user:
        return jsonify({"success": False, "message": "Usuario no encontrado."}), 401

    if password == user[6]:
        session['usuario'] = {
            'id': user[0],
            'nombre': user[1],
            'apellido': user[2],
            'edad': user[3],
            'discapacidad': user[4],
            'email': user[5],
        }

        try:
            cur.execute("INSERT INTO historial_sesiones (usuario_id) VALUES (%s)", (user[0],))
            mysql.connection.commit()
        except Exception as e:
            print("Error guardando historial:", e)

        cur.execute("SELECT id, nombre FROM puntos_parada ORDER BY id")
        puntos = cur.fetchall()

        cur.execute("""
            SELECT r.id, r.nombre, p.nombre
            FROM rutas_bus r
            JOIN puntos_parada p ON r.punto_parada_id = p.id
            ORDER BY r.id
        """)
        rutas = cur.fetchall()

        return jsonify({
            "success": True,
            "message": "Inicio de sesión exitoso",
            "user": session['usuario'],
            "puntos": puntos,
            "rutas": rutas
        })
    else:
        return jsonify({"success": False, "message": "Contraseña incorrecta."}), 401


@app.route('/solicitar_codigo_QR')
def solicitar_codigo_qr():
    if 'usuario' not in session:
        return redirect('/')
    cur = mysql.connection.cursor()
    
    cur.execute("SELECT id, nombre, apellido, email, edad, discapacidad FROM usuarios WHERE id = %s", (session['usuario']['id'],))
    user_row = cur.fetchone()
    usuario_actualizado = {
        'id': user_row[0],
        'nombre': user_row[1],
        'apellido': user_row[2],
        'email': user_row[3],
        'edad': user_row[4],
        'discapacidad': user_row[5]
    }
    cur.execute("SELECT id, nombre FROM puntos_parada ORDER BY id")
    puntos = cur.fetchall()
    cur.execute("""
        SELECT r.id, r.nombre, p.nombre
        FROM rutas_bus r
        JOIN puntos_parada p ON r.punto_parada_id = p.id
        ORDER BY r.id
    """)
    rutas = cur.fetchall()
    return render_template('solicitar_codigo_QR.html', usuario=usuario_actualizado, puntos=puntos, rutas=rutas)

@app.route('/generar_qr', methods=['POST'])
def generar_qr():
    if 'usuario' not in session:
        return "Usuario no autenticado", 401

    usuario = session['usuario']
    punto_id = request.form.get('punto-parada')
    ruta_id = request.form.get('ruta-bus')

    cur = mysql.connection.cursor()
    cur.execute("SELECT nombre FROM puntos_parada WHERE id = %s", (punto_id,))
    punto_nombre = cur.fetchone()
    punto_nombre = punto_nombre[0] if punto_nombre else 'No especificado'

    cur.execute("""
        SELECT r.nombre, p.nombre
        FROM rutas_bus r
        JOIN puntos_parada p ON r.punto_parada_id = p.id
        WHERE r.id = %s
    """, (ruta_id,))
    ruta_data = cur.fetchone()
    ruta_nombre, punto_relacionado = ruta_data if ruta_data else ('No especificada', 'No especificado')

    discapacidad = usuario['discapacidad'] if usuario['discapacidad'] != 'Ninguna' else 'Ninguna'
    tercera_edad = 'Si' if usuario['edad'] >= 65 else 'No'

    contenido_qr = f"""
Nombre: {usuario['nombre']}
Apellidos: {usuario['apellido']}
Discapacidad: {discapacidad}
Tercera edad: {tercera_edad}
Punto de parada: {punto_nombre}
Ruta de bus: {ruta_nombre}
    """.strip()

    cur.execute("""
        INSERT INTO historial_QR (Usuario_id, Punto_id, Ruta_id)
        VALUES (%s, %s, %s)
    """, (usuario['id'], punto_id, ruta_id))
    mysql.connection.commit()

    img = qrcode.make(contenido_qr)
    buffer = io.BytesIO()
    img.save(buffer, format="PNG")
    img_base64 = base64.b64encode(buffer.getvalue()).decode("utf-8")
    return render_template("Resultado_QR.html", qrCodeUrl="data:image/png;base64," + img_base64)

@app.route('/historial_qr')
def historial_qr():
    if 'usuario' not in session:
        return redirect('/')
    cur = mysql.connection.cursor()
    cur.execute("""
        SELECT h.id, p.nombre, r.nombre, h.fecha_hora
        FROM historial_QR h
        JOIN puntos_parada p ON h.punto_id = p.id
        JOIN rutas_bus r ON h.ruta_id = r.id
        WHERE h.usuario_id = %s
        ORDER BY h.fecha_hora DESC
    """, (session['usuario']['id'],))
    historial = [
        {
            'id': row[0],
            'punto': row[1],
            'ruta': row[2],
            'fecha': row[3].strftime("%Y-%m-%d %H:%M")
        }
        for row in cur.fetchall()
    ]
    return render_template("historial_qr.html", historial=historial)

@app.route('/qr/ver/<int:qr_id>')
def visualizar_qr(qr_id):
    if 'usuario' not in session:
        return redirect('/')

    cur = mysql.connection.cursor()
    cur.execute("""
        SELECT u.nombre, u.apellido, u.edad, u.discapacidad, p.nombre, r.nombre
        FROM historial_QR h
        JOIN usuarios u ON h.usuario_id = u.id
        JOIN puntos_parada p ON h.punto_id = p.id
        JOIN rutas_bus r ON h.ruta_id = r.id
        WHERE h.id = %s AND h.usuario_id = %s
    """, (qr_id, session['usuario']['id']))
    datos = cur.fetchone()
    if not datos:
        return "No autorizado o código QR no encontrado", 403

    nombre, apellido, edad, discapacidad, punto, ruta = datos
    tercera_edad = "Si" if edad >= 65 else "No"
    discapacidad = discapacidad if discapacidad != 'Ninguna' else 'Ninguna'

    contenido_qr = f"""
Nombre: {nombre}
Apellidos: {apellido}
Discapacidad: {discapacidad}
Tercera edad: {tercera_edad}
Punto de parada: {punto}
Ruta de bus: {ruta}
    """.strip()

    img = qrcode.make(contenido_qr)
    buffer = io.BytesIO()
    img.save(buffer, format="PNG")
    img_base64 = base64.b64encode(buffer.getvalue()).decode("utf-8")
    return render_template("Resultado_QR.html", qrCodeUrl="data:image/png;base64," + img_base64)

@app.route('/qr/descargar/<int:qr_id>')
def descargar_qr(qr_id):
    if 'usuario' not in session:
        return redirect('/')

    cur = mysql.connection.cursor()
    cur.execute("""
        SELECT u.nombre, u.apellido, u.edad, u.discapacidad, p.nombre, r.nombre
        FROM historial_QR h
        JOIN usuarios u ON h.usuario_id = u.id
        JOIN puntos_parada p ON h.punto_id = p.id
        JOIN rutas_bus r ON h.ruta_id = r.id
        WHERE h.id = %s AND h.usuario_id = %s
    """, (qr_id, session['usuario']['id']))
    datos = cur.fetchone()
    if not datos:
        return "No autorizado o código QR no encontrado", 403

    nombre, apellido, edad, discapacidad, punto, ruta = datos
    tercera_edad = "Si" if edad >= 65 else "No"
    discapacidad = discapacidad if discapacidad != 'Ninguna' else 'Ninguna'

    contenido_qr = f"""
Nombre: {nombre}
Apellidos: {apellido}
Discapacidad: {discapacidad}
Tercera edad: {tercera_edad}
Punto de parada: {punto}
Ruta de bus: {ruta}
    """.strip()

    img = qrcode.make(contenido_qr)
    buffer = io.BytesIO()
    img.save(buffer, format="PNG")
    buffer.seek(0)
    return send_file(buffer, mimetype='image/png', as_attachment=True, download_name=f"QR_{qr_id}.png")

@app.route('/qr/eliminar/<int:qr_id>', methods=['POST'])
def eliminar_qr(qr_id):
    if 'usuario' not in session:
        return redirect('/')

    cur = mysql.connection.cursor()
    try:
        cur.execute("SELECT id FROM historial_QR WHERE id = %s AND usuario_id = %s", (qr_id, session['usuario']['id']))
        if not cur.fetchone():
            return "No autorizado o QR no encontrado", 403

        cur.execute("DELETE FROM historial_QR WHERE id = %s", (qr_id,))
        mysql.connection.commit()
        return redirect(url_for('historial_qr'))
    except Exception as e:
        print("Error al eliminar QR:", e)
        return "Error al eliminar", 500
    
@app.route('/gestion')
def gestion():
    cur = mysql.connection.cursor()
    cur.execute("SELECT * FROM rutas_bus")
    rutas = [{'id': row[0], 'nombre': row[1]} for row in cur.fetchall()]
    cur.execute("SELECT * FROM puntos_parada")
    paradas = [{'id': row[0], 'nombre': row[1]} for row in cur.fetchall()]
    cur.close()
    return render_template("gestion_rutas_paradas.html", rutas=rutas, paradas=paradas)

@app.route('/info')
def info():
    # Si no hay sesión, redirigimos al login
    if 'usuario' not in session:
        return redirect(url_for('mostrar_login'))

    usuario_id = session['usuario'].get('id')
    if not usuario_id:
        session.clear()
        return redirect(url_for('mostrar_login'))

    cur = mysql.connection.cursor()
    try:
        cur.execute(
            "SELECT id, nombre, apellido, email, edad, discapacidad "
            "FROM usuarios WHERE id = %s",
            (usuario_id,)
        )
        row = cur.fetchone()
        if not row:
            # usuario no encontrado -> limpiar sesión y redirigir
            session.clear()
            return redirect(url_for('mostrar_login'))

        usuario = {
            'id': row[0],
            'nombre': row[1],
            'apellido': row[2],
            'email': row[3],
            'edad': row[4],
            'discapacidad': row[5]
        }

        return render_template('info.html', usuario=usuario)

    finally:
        cur.close()


@app.route('/agregar_ruta', methods=['POST'])
def agregar_ruta():
    nombre_ruta = request.form['nombre_ruta']
    punto_parada_id = request.form['punto_parada_id']

    cur = mysql.connection.cursor()
    cur.execute("INSERT INTO rutas_bus (nombre, punto_parada_id) VALUES (%s, %s)", (nombre_ruta, punto_parada_id))
    mysql.connection.commit()
    cur.close()

    return redirect(url_for('gestion'))


@app.route('/editar_ruta/<int:id>', methods=['POST'])
def editar_ruta(id):
    nombre = request.form['nombre_ruta']
    cur = mysql.connection.cursor()
    cur.execute("UPDATE rutas_bus SET nombre=%s WHERE id=%s", [nombre, id])
    mysql.connection.commit()
    return redirect(url_for('gestion'))

@app.route('/eliminar_ruta/<int:id>', methods=['POST'])
def eliminar_ruta(id):
    cur = mysql.connection.cursor()
    cur.execute("DELETE FROM rutas_bus WHERE id=%s", [id])
    mysql.connection.commit()
    return redirect(url_for('gestion'))

@app.route('/agregar_parada', methods=['POST'])
def agregar_parada():
    nombre = request.form['nombre_parada']
    cur = mysql.connection.cursor()
    cur.execute("INSERT INTO puntos_parada (nombre) VALUES (%s)", [nombre])
    mysql.connection.commit()
    return redirect(url_for('gestion'))

@app.route('/editar_parada/<int:id>', methods=['POST'])
def editar_parada(id):
    nombre = request.form['nombre_parada']
    cur = mysql.connection.cursor()
    cur.execute("UPDATE puntos_parada SET nombre=%s WHERE id=%s", [nombre, id])
    mysql.connection.commit()
    cur.close()
    return redirect(url_for('gestion'))

@app.route('/eliminar_parada/<int:id>', methods=['POST'])
def eliminar_parada(id):
    cur = mysql.connection.cursor()
    cur.execute("DELETE FROM puntos_parada WHERE id=%s", [id])
    mysql.connection.commit()
    cur.close()
    return redirect(url_for('gestion'))

@app.route('/reporte', methods=['GET', 'POST'])
def reporte():
    cur = mysql.connection.cursor()

    # Obtener listas para filtros
    cur.execute("SELECT id, nombre FROM usuarios")
    usuarios = cur.fetchall()
    cur.execute("SELECT id, nombre FROM puntos_parada")
    paradas = cur.fetchall()
    cur.execute("SELECT id, nombre FROM rutas_bus")
    rutas = cur.fetchall()

    # Filtros por formulario
    usuario_id = request.form.get('usuario_id')
    parada_id = request.form.get('parada_id')
    ruta_id = request.form.get('ruta_id')
    fecha_inicio = request.form.get('fecha_inicio')
    fecha_fin = request.form.get('fecha_fin')
    if fecha_inicio:
        fecha_inicio += " 00:00:00"
    if fecha_fin:
        fecha_fin += " 23:59:59"
    
    query = """
        SELECT u.nombre, u.apellido, p.nombre, r.nombre, h.fecha_hora
        FROM historial_QR h
        JOIN usuarios u ON h.usuario_id = u.id
        JOIN puntos_parada p ON h.punto_id = p.id
        JOIN rutas_bus r ON h.ruta_id = r.id
        WHERE 1=1
    """
    filtros = []

    if usuario_id:
        query += " AND u.id = %s"
        filtros.append(usuario_id)
    if parada_id:
        query += " AND p.id = %s"
        filtros.append(parada_id)
    if ruta_id:
        query += " AND r.id = %s"
        filtros.append(ruta_id)
    if fecha_inicio:
        query += " AND h.fecha_hora >= %s"
        filtros.append(fecha_inicio)
    if fecha_fin:
        query += " AND h.fecha_hora <= %s"
        filtros.append(fecha_fin)

    query += " ORDER BY h.fecha_hora DESC"

    cur.execute(query, filtros)
    registros_qr = cur.fetchall()

    # Historial de sesiones
    cur.execute("""
        SELECT s.fecha_hora_inicio, u.nombre, u.apellido
        FROM historial_sesiones s
        JOIN usuarios u ON s.usuario_id = u.id
        ORDER BY s.fecha_hora_inicio DESC
    """)
    sesiones = cur.fetchall()

    return render_template("reporte.html",
                           usuarios=usuarios,
                           paradas=paradas,
                           rutas=rutas,
                           registros_qr=registros_qr,
                           sesiones=sesiones,
                           filtros=request.form)

@app.route('/actualizar_usuario', methods=['POST'])
def actualizar_usuario():
    if 'usuario' not in session:
        return jsonify({"success": False, "message": "No autenticado"}), 401

    datos = request.json
    nombre = datos.get('nombre')
    apellido = datos.get('apellido')
    correo = datos.get('correo')

    cur = mysql.connection.cursor()
    try:
        cur.execute("""
            UPDATE usuarios 
            SET nombre = %s, apellido = %s, email = %s
            WHERE id = %s
        """, (nombre, apellido, correo, session['usuario']['id']))
        mysql.connection.commit()

        # Actualizamos la sesión
        session['usuario']['nombre'] = nombre
        session['usuario']['apellido'] = apellido
        session['usuario']['correo'] = correo

        return jsonify({"success": True, "message": "Datos actualizados correctamente", "usuario": session['usuario']})
    except Exception as e:
        print("Error actualizar_usuario:", e)
        return jsonify({"success": False, "message": "Error al actualizar"}), 500
    finally:
        cur.close()

@app.route('/reporte/descargar/pdf', methods=['POST'])
def descargar_reporte_qr_pdf():
    cur = mysql.connection.cursor()

    usuario_id = request.form.get('usuario_id')
    parada_id = request.form.get('parada_id')
    ruta_id = request.form.get('ruta_id')
    fecha_inicio = request.form.get('fecha_inicio')
    fecha_fin = request.form.get('fecha_fin')

    if fecha_inicio:
        fecha_inicio += " 00:00:00"
    if fecha_fin:
        fecha_fin += " 23:59:59"

    query = """
        SELECT u.nombre, u.apellido, p.nombre, r.nombre, h.fecha_hora
        FROM historial_QR h
        JOIN usuarios u ON h.usuario_id = u.id
        JOIN puntos_parada p ON h.punto_id = p.id
        JOIN rutas_bus r ON h.ruta_id = r.id
        WHERE 1=1
    """
    filtros = []

    if usuario_id:
        query += " AND u.id = %s"
        filtros.append(usuario_id)
    if parada_id:
        query += " AND p.id = %s"
        filtros.append(parada_id)
    if ruta_id:
        query += " AND r.id = %s"
        filtros.append(ruta_id)
    if fecha_inicio:
        query += " AND h.fecha_hora >= %s"
        filtros.append(fecha_inicio)
    if fecha_fin:
        query += " AND h.fecha_hora <= %s"
        filtros.append(fecha_fin)

    query += " ORDER BY h.fecha_hora DESC"
    cur.execute(query, filtros)
    registros = cur.fetchall()

    buffer = io.BytesIO()
    pdf = canvas.Canvas(buffer, pagesize=letter)
    pdf.setTitle("Reporte de códigos QR generados")

    pdf.drawString(50, 750, "Reporte de Códigos QR Generados")
    pdf.drawString(50, 735, f"Total registros: {len(registros)}")
    y = 710

    pdf.setFont("Helvetica", 10)

    pdf.drawString(50, y, "Nombre")
    pdf.drawString(150, y, "Parada")
    pdf.drawString(300, y, "Ruta")
    pdf.drawString(450, y, "Fecha")
    y -= 20

    for r in registros:
        if y < 40:
            pdf.showPage()
            y = 750
        pdf.drawString(50, y, f"{r[0]} {r[1]}")
        pdf.drawString(150, y, r[2])
        pdf.drawString(300, y, r[3])
        pdf.drawString(450, y, r[4].strftime("%Y-%m-%d %H:%M"))
        y -= 18

    pdf.save()
    buffer.seek(0)

    return send_file(buffer, mimetype='application/pdf',
                     download_name="reporte_qr.pdf", as_attachment=True)

if __name__ == '__main__':
    app.run(host="0.0.0.0", port=int(os.getenv("PORT", 5000)))

    
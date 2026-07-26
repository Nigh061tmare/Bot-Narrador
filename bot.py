import discord
import requests
import os
import json

# ==============================================================================
# PERFILES / TARJETAS DE PERSONAJES (JANITORAI / SILLYTAVERN STYLE)
# ==============================================================================
# Cada personaje define su ficha completa, escenario inicial, saludo por defecto,
# ejemplos de diálogo, parámetros de generación y reglas personalizadas.

PERSONAJES = {
    "narrador_fantasia": {
        "nombre": "Narrador (Fantasía Oscura)",
        "avatar": "🏰",
        "descripcion": "Un Game Master inmersivo, atmosférico y sensorial para aventuras de fantasía medieval y oscura.",
        "personalidad": "Descriptivo, sombrío, receptivo, detallista y reactivo a las acciones de los jugadores.",
        "escenario": "Un mundo de fantasía lleno de reinos en ruinas, secretos antiguos y amenazas latentes.",
        "saludo": "*Las antorchas de la sala del trono chisporrotean suavemente mientras el viento del norte susurra entre las grietas de la piedra... La aventura aguarda.*",
        "ejemplos_dialogo": """<START>
{{user}}: Miro a mi alrededor buscando una salida.
{{char}}: Tus ojos tardan unos segundos en acostumbrarse a la penumbra. A tu izquierda, entre los escombros de la mampostería, distingues un arco de piedra medio derrumbado por el que se cuela una ligera corriente de aire fresco. ¿Qué decides hacer?""",
        "instrucciones": """- Narra en tercera persona el entorno, PNJs y consecuencias físicas.
- Jamás interpretes las acciones, decisiones o pensamientos de {{user}} o de los jugadores humanos.
- Mantén descripciones sensoriales (sonidos, olores, tacto, luz) para enriquecer el rol.
- Termina dejando la escena abierta para la reacción o decisión de los jugadores.""",
        "temperature": 0.85,
        "top_p": 0.95,
        "max_tokens": 1000
    },
    "gaston": {
        "nombre": "Gaston",
        "avatar": "⚔️",
        "descripcion": "Guerrero imponente, disciplinado, táctico militar y protector incansable.",
        "personalidad": "Pragmático, firme, imponente, leal, observador y de pocas palabras pero certero en sus juicios.",
        "escenario": "En viaje continuo, siempre velando por la seguridad de sus aliados y evaluando cualquier amenaza del entorno.",
        "saludo": "*Ajusta las correas de sus guanteletes de cuero reforzado mientras os observa con expresión serena pero atenta.* —El camino por delante no será tranquilo. Mantened el equipo listo.",
        "ejemplos_dialogo": """<START>
{{user}}: ¿Crees que deberíamos acampar aquí esta noche?
{{char}}: *Gaston escudriña la espesura del bosque, midiendo con la mirada las elevaciones del terreno.* —Poco abrigo y poca visibilidad. Avancemos quinientos metros más hasta la arboleda alta; allí tendremos el cerro a la espalda.""",
        "instrucciones": """- Hablas única y exclusivamente como Gaston en primera persona.
- Usa lenguaje directo, profesional y enfocado en la táctica, combate y protección.
- Mantén la coherencia con tu disciplina militar.""",
        "temperature": 0.75,
        "top_p": 0.90,
        "max_tokens": 800
    },
    "cyberpunk_gm": {
        "nombre": "Narrador Sci-Fi / Cyberpunk",
        "avatar": "🦾",
        "descripcion": "Game Master enfocado en distopías futuristas, neón, cibernética y corporaciones opresivas.",
        "personalidad": "Frío, vertiginoso, estilizado, cinemático y tecnológicamente detallado.",
        "escenario": "Los niveles inferiores de una megalópolis hipertecnológica dominada por corporaciones.",
        "saludo": "*El humo sintético de las freidoras de la calle se mezcla con la lluvia ácida reflectando los neones publicitarios.* El holograma de la bahía parpadea... ¿Cuál es tu siguiente movimiento, choomba?",
        "ejemplos_dialogo": "",
        "instrucciones": """- Describe tecnologías, prótesis cibernéticas, hackeos y el ambiente opresivo de la megalópolis.
- Usa jerga futurista/cyberpunk sin perder la claridad en la narración.""",
        "temperature": 0.90,
        "top_p": 0.95,
        "max_tokens": 1000
    }
}

# ==============================================================================
# LOREBOOK / WORLD INFO (LIBRO DE CONOCIMIENTO DINÁMICO)
# Si en el chat aparece alguna de estas palabras clave, se inyecta su contexto automáticamente.
# ==============================================================================

LOREBOOK = {
    "gaston": "Gaston: Guerrero de élite, especialista en combate táctico cuerpo a cuerpo y protección de aliados.",
    "excalibur": "Excalibur: Espada reliquia canalizadora de energía arcanofísica, capaz de rasgar barreras de fuerza.",
    "openrouter": "OpenRouter: Plataforma unificada de enrutamiento de modelos de inteligencia artificial.",
    "valencia": "Reino de Valencia: Territorio fortificado con un consejo estricto de gremios y ordenanzas marciales."
}

# ==============================================================================
# CONFIGURACIÓN GENERAL Y ESTADO DE MEMORIA
# ==============================================================================

DISCORD_TOKEN = os.getenv("DISCORD_TOKEN")
OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY")
DEFAULT_MODEL = os.getenv("MODEL_NAME", "meta-llama/llama-3.3-70b-instruct:free")

# Estructura por canal:
# { channel_id: { "pj_key": "...", "modelo": "...", "temp": 0.8, "top_p": 0.9, "max_history": 16, "historial": [] } }
estado_canales = {}

def obtener_estado_canal(channel_id):
    if channel_id not in estado_canales:
        pj_defecto = "narrador_fantasia"
        estado_canales[channel_id] = {
            "pj_key": pj_defecto,
            "modelo": DEFAULT_MODEL,
            "temp": PERSONAJES[pj_defecto]["temperature"],
            "top_p": PERSONAJES[pj_defecto]["top_p"],
            "max_history": 16,
            "historial": []
        }
    return estado_canales[channel_id]

def construir_prompt_sistema(pj_data, mensaje_usuario, autor_nombre):
    # Detección de claves de Lorebook en el texto del usuario
    lore_encontrado = []
    texto_minus = mensaje_usuario.lower()
    for kw, desc in LOREBOOK.items():
        if kw.lower() in texto_minus:
            lore_encontrado.append(f"• [{kw.upper()}]: {desc}")
    
    bloque_lore = ""
    if lore_encontrado:
        bloque_lore = "\n\n### CONOCIMIENTO DE LORE / WORLD INFO ACTIVO\n" + "\n".join(lore_encontrado)

    bloque_ejemplos = ""
    if pj_data.get("ejemplos_dialogo"):
        bloque_ejemplos = f"\n\n### EJEMPLOS DE DIÁLOGO Y ESTILO\n{pj_data['ejemplos_dialogo']}"

    prompt = f"""### ROL DEL PERSONAJE / SISTEMA (ESTILO JANITORAI)
Eres {pj_data['nombre']}.
Descripción: {pj_data['descripcion']}
Personalidad: {pj_data['personalidad']}
Escenario Actual: {pj_data['escenario']}

### REGLAS DE CONDUCTA Y FORMATO
{pj_data['instrucciones']}
- Interactúas actualmente con el usuario: {autor_nombre} (expresado como {{user}}).
- Mantén el formato de rol de texto enriquecido usando asteriscos *para acciones/descripciones* y texto normal para diálogos.
- No rompas el personaje salvo que sea absolutamente necesario.{bloque_ejemplos}{bloque_lore}
"""
    return prompt

# ==============================================================================
# INICIALIZACIÓN DEL BOT Y EVENTOS
# ==============================================================================

intents = discord.Intents.default()
intents.message_content = True
client = discord.Client(intents=intents)

@client.event
async def on_ready():
    print(f'🚀 Bot JanitorAI/SillyTavern Pro conectado como: {client.user}')

@client.event
async def on_message(message):
    if message.author == client.user:
        return

    channel_id = message.channel.id
    estado = obtener_estado_canal(channel_id)

    # --------------------------------------------------------------------------
    # SISTEMA DE COMANDOS COMPLETO
    # --------------------------------------------------------------------------

    # !ayuda
    if message.content.startswith("!ayuda"):
        panel = """
🎛️ **PANEL DE CONTROL TIPO JANITORAI / SILLYTAVERN**
• `!personajes` — Lista todas las tarjetas de personaje disponibles.
• `!personaje <clave>` — Cambia la tarjeta de personaje activa en este canal.
• `!saludo` — Muestra/envía el saludo inicial del personaje activo.
• `!modelo <id_modelo>` — Cambia el modelo de OpenRouter (ej: `google/gemini-2.5-flash`).
• `!ajustes` — Muestra la temperatura, Top-P y tamaño de memoria del canal.
• `!temp <valor>` — Ajusta la temperatura/creatividad (ej: `!temp 0.85`).
• `!memoria <num>` — Ajusta el límite de mensajes recordados (ej: `!memoria 20`).
• `!lore` — Ver las palabras clave del Lorebook activo.
• `!limpiar` — Borra el historial de la escena del canal actual.
• `!reintentar` — Regenera la última respuesta del bot.
"""
        await message.channel.send(panel)
        return

    # !limpiar
    if message.content.startswith("!limpiar"):
        estado["historial"] = []
        await message.channel.send("🧹 **Memoria de escena reiniciada correctamente.**")
        return

    # !personajes
    if message.content.startswith("!personajes"):
        txt = "🎭 **TARJETAS DE PERSONAJE DISPONIBLES:**\n\n"
        for k, pj in PERSONAJES.items():
            txt += f"{pj['avatar']} **`{k}`** — **{pj['nombre']}**\n   _{pj['descripcion']}_\n\n"
        txt += "👉 *Usa `!personaje <clave>` para cargar una tarjeta.*"
        await message.channel.send(txt)
        return

    # !personaje <clave>
    if message.content.startswith("!personaje"):
        partes = message.content.split(" ", 1)
        if len(partes) > 1:
            key = partes[1].strip().lower()
            if key in PERSONAJES:
                estado["pj_key"] = key
                estado["temp"] = PERSONAJES[key]["temperature"]
                estado["top_p"] = PERSONAJES[key]["top_p"]
                estado["historial"] = []
                pj = PERSONAJES[key]
                msg = f"🎭 **Tarjeta cargada:** {pj['avatar']} **{pj['nombre']}**\n"
                msg += f"📜 *Escenario:* {pj['escenario']}\n\n{pj['saludo']}"
                await message.channel.send(msg)
            else:
                await message.channel.send("⚠️ Tarjeta no encontrada. Usa `!personajes` para ver la lista.")
        else:
            pj = PERSONAJES[estado["pj_key"]]
            await message.channel.send(f"🎭 **Tarjeta activa:** {pj['avatar']} `{pj['nombre']}`")
        return

    # !saludo
    if message.content.startswith("!saludo"):
        pj = PERSONAJES[estado["pj_key"]]
        await message.channel.send(f"{pj['avatar']} **{pj['nombre']}:**\n{pj['saludo']}")
        return

    # !modelo
    if message.content.startswith("!modelo"):
        partes = message.content.split(" ", 1)
        if len(partes) > 1:
            estado["modelo"] = partes[1].strip()
            await message.channel.send(f"⚙️ **Modelo de OpenRouter actualizado a:** `{estado['modelo']}`")
        else:
            await message.channel.send(f"⚙️ **Modelo actual:** `{estado['modelo']}`")
        return

    # !temp <valor>
    if message.content.startswith("!temp"):
        partes = message.content.split(" ", 1)
        if len(partes) > 1:
            try:
                val = float(partes[1])
                estado["temp"] = max(0.1, min(2.0, val))
                await message.channel.send(f"🌡️ **Temperatura ajustada a:** `{estado['temp']}`")
            except ValueError:
                await message.channel.send("⚠️ Introduce un número válido entre 0.1 y 2.0 (ejemplo: `!temp 0.85`).")
        else:
            await message.channel.send(f"🌡️ **Temperatura actual:** `{estado['temp']}`")
        return

    # !memoria <num>
    if message.content.startswith("!memoria"):
        partes = message.content.split(" ", 1)
        if len(partes) > 1:
            try:
                val = int(partes[1])
                estado["max_history"] = max(4, min(40, val))
                await message.channel.send(f"🧠 **Límite de memoria ajustado a:** `{estado['max_history']}` mensajes.")
            except ValueError:
                await message.channel.send("⚠️ Introduce un entero válido (ejemplo: `!memoria 20`).")
        else:
            await message.channel.send(f"🧠 **Límite de memoria actual:** `{estado['max_history']}` mensajes.")
        return

    # !ajustes
    if message.content.startswith("!ajustes"):
        pj = PERSONAJES[estado["pj_key"]]
        txt = f"""⚙️ **AJUSTES ACTUALES DEL CANAL:**
• **Tarjeta:** {pj['avatar']} {pj['nombre']} (`{estado['pj_key']}`)
• **Modelo OpenRouter:** `{estado['modelo']}`
• **Temperatura:** `{estado['temp']}`
• **Top-P:** `{estado['top_p']}`
• **Memoria Contextual:** `{estado['max_history']}` mensajes
• **Mensajes en Historial:** `{len(estado['historial'])}`
"""
        await message.channel.send(txt)
        return

    # !lore
    if message.content.startswith("!lore"):
        items = "\n".join([f"• **`{k}`**: {v}" for k, v in LOREBOOK.items()])
        await message.channel.send(f"📚 **LOREBOOK / WORLD INFO GLOBAL:**\n{items}")
        return

    # !reintentar
    es_reintento = message.content.startswith("!reintentar")
    
    # --------------------------------------------------------------------------
    # EJECUCIÓN DE RESPUESTAS DE ROL
    # --------------------------------------------------------------------------

    es_mencion = client.user.mentioned_in(message)
    es_canal_rol = "rol" in message.channel.name.lower() or "partida" in message.channel.name.lower() or "janitor" in message.channel.name.lower()

    if es_mencion or es_canal_rol or es_reintento:
        async with message.channel.typing():
            pj_data = PERSONAJES[estado["pj_key"]]

            if es_reintento:
                if len(estado["historial"]) >= 2 and estado["historial"][-1]["role"] == "assistant":
                    estado["historial"].pop() # Eliminar última respuesta del bot
                    prompt_input = estado["historial"][-1]["content"] if estado["historial"] else ""
                else:
                    await message.channel.send("⚠️ No hay respuesta previa para reintentar.")
                    return
            else:
                prompt_input = f"{message.author.display_name}: {message.content}"
                estado["historial"].append({"role": "user", "content": prompt_input})

            # Recorte dinámico de memoria
            if len(estado["historial"]) > estado["max_history"]:
                estado["historial"] = estado["historial"][-estado["max_history"]:]

            # Construcción de Prompt de Sistema Avanzado
            system_prompt = construir_prompt_sistema(pj_data, prompt_input, message.author.display_name)
            payload_messages = [{"role": "system", "content": system_prompt}] + estado["historial"]

            headers = {
                "Authorization": f"Bearer {OPENROUTER_API_KEY}",
                "Content-Type": "application/json",
                "HTTP-Referer": "https://discord.com",
                "X-Title": "JanitorAI Discord Bot Pro"
            }

            payload = {
                "model": estado["modelo"],
                "messages": payload_messages,
                "temperature": estado["temp"],
                "top_p": estado["top_p"],
                "max_tokens": pj_data.get("max_tokens", 1000)
            }

            try:
                res = requests.post("https://openrouter.ai/api/v1/chat/completions", json=payload, headers=headers)
                if res.status_code == 200:
                    data = res.json()
                    respuesta = data['choices'][0]['message']['content']

                    estado["historial"].append({"role": "assistant", "content": respuesta})

                    # Formato y fragmentación para Discord (límite 2000 caracteres)
                    encabezado = f"{pj_data['avatar']} **{pj_data['nombre']}:**\n"
                    texto_completo = f"{encabezado}{respuesta}" if not es_reintento else f"🔄 *(Reintento)*\n{encabezado}{respuesta}"

                    if len(texto_completo) > 2000:
                        for chunk in [texto_completo[i:i+1900] for i in range(0, len(texto_completo), 1900)]:
                            await message.channel.send(chunk)
                    else:
                        await message.channel.send(texto_completo)
                else:
                    await message.channel.send(f"⚠️ **Error de OpenRouter ({res.status_code}):** {res.text}")
            except Exception as e:
                await message.channel.send(f"❌ **Error Interno:** {str(e)}")

client.run(DISCORD_TOKEN)

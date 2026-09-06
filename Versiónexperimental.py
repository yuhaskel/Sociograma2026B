import streamlit as st
import json
import networkx as nx
from pyvis.network import Network
import tempfile
import os
import re

# =========================
# Configuración de Página
# =========================
st.set_page_config(page_title="Sociometría Interactiva", layout="wide")

st.markdown(
    """
    <style>
    [data-testid="stSidebar"] {
        min-width: 420px;
        max-width: 550px;
        width: 480px;
    }
    .role-badge {
        padding: 4px 8px;
        border-radius: 4px;
        font-weight: bold;
        display: inline-block;
        margin-bottom: 5px;
    }
    </style>
    """,
    unsafe_allow_html=True,
)

# =========================
# Constantes y Archivos de Persistencia
# =========================
FILE_GRUPOS = "grupos_guardados.json"
FILE_NOTAS = "notas_docentes.json"

MAPA_CURSOS = {
    "curso1": "8°A",
    "curso2": "8°B",
    "curso3": "8°C"
}

# =========================
# Funciones de Utilidad (Carga y Persistencia)
# =========================
def normalizar_nombre(nombre):
    if not nombre: return "DESCONOCIDO"
    nombre = re.sub(r'\(.*?\)', '', nombre)
    nombre = re.sub(r'\s+', ' ', nombre.strip()).upper()
    return nombre

def cargar_desde_carpeta(ruta_carpeta, nombre_curso):
    data_parcial = {}
    if not os.path.exists(ruta_carpeta): return data_parcial
    archivos = [f for f in os.listdir(ruta_carpeta) if f.endswith('.json')]
    
    for archivo in archivos:
        try:
            with open(os.path.join(ruta_carpeta, archivo), 'r', encoding='utf-8') as f:
                contenido = json.load(f)
            nombre = contenido.get("Nombre")
            ranking = contenido.get("Seleccion_Jerarquica", {})
            if nombre:
                origen = normalizar_nombre(nombre)
                conexiones = {normalizar_nombre(k): int(v) if str(v).isdigit() else 99 for k, v in ranking.items()}
                data_parcial[origen] = {"curso": nombre_curso, "conexiones": conexiones, "raw_ranking": ranking}
        except: pass
    return data_parcial

# --- Persistencia de Grupos Guardados ---
def leer_grupos_guardados():
    if not os.path.exists(FILE_GRUPOS): return {}
    try:
        with open(FILE_GRUPOS, 'r', encoding='utf-8') as f: return json.load(f)
    except: return {}

def guardar_nuevo_grupo(nombre_grupo, lista_alumnos):
    grupos = leer_grupos_guardados()
    grupos[nombre_grupo] = lista_alumnos
    with open(FILE_GRUPOS, 'w', encoding='utf-8') as f: json.dump(grupos, f, ensure_ascii=False, indent=4)

def eliminar_grupo(nombre_grupo):
    grupos = leer_grupos_guardados()
    if nombre_grupo in grupos:
        del grupos[nombre_grupo]
        with open(FILE_GRUPOS, 'w', encoding='utf-8') as f: json.dump(grupos, f, ensure_ascii=False, indent=4)

# --- Persistencia de Notas Docentes ---
def leer_notas_docentes():
    if not os.path.exists(FILE_NOTAS): return {}
    try:
        with open(FILE_NOTAS, 'r', encoding='utf-8') as f: return json.load(f)
    except: return {}

def guardar_nota_docente(estudiante, texto_nota):
    notas = leer_notas_docentes()
    notas[estudiante] = texto_nota
    with open(FILE_NOTAS, 'w', encoding='utf-8') as f: json.dump(notas, f, ensure_ascii=False, indent=4)

# --- Checkbox con Callbacks ---
def crear_grilla_checkbox(nombres, key_prefix, lista_preseleccion=None):
    seleccionados = []
    key_todos = f"all_{key_prefix}"
    
    def toggle_todos():
        estado = st.session_state[key_todos]
        for n in nombres:
            st.session_state[f"{key_prefix}_{n}"] = estado

    st.checkbox("Seleccionar Todos", key=key_todos, on_change=toggle_todos)
    
    col1, col2 = st.columns(2)
    for i, n in enumerate(nombres):
        key_individual = f"{key_prefix}_{n}"
        if key_individual not in st.session_state:
            default_val = (lista_preseleccion is not None and n in lista_preseleccion)
            st.session_state[key_individual] = default_val

        with (col1 if i % 2 == 0 else col2):
            if st.checkbox(n, key=key_individual):
                seleccionados.append(n)
                
    return seleccionados

# =========================
# INYECCIÓN DE JAVASCRIPT CON FIJACIÓN DE NODOS AL ARRASTRAR
# =========================
def inyectar_botones_imagen_hd_estable(html_str):
    script_botones = """
    <script>
    function centrarGrafo() { if (typeof network !== 'undefined') network.fit({ animation: { duration: 1000 } }); }

    function descargarImagenHD() {
        var originalCanvas = document.getElementsByTagName('canvas')[0];
        if (!originalCanvas) { alert("No se encontró el grafo."); return; }

        var scaleFactor = 4;
        var hiddenCanvas = document.createElement('canvas');
        hiddenCanvas.width = originalCanvas.width * scaleFactor;
        hiddenCanvas.height = originalCanvas.height * scaleFactor;
        var hiddenCtx = hiddenCanvas.getContext('2d');

        hiddenCtx.fillStyle = '#ffffff';
        hiddenCtx.fillRect(0, 0, hiddenCanvas.width, hiddenCanvas.height);
        hiddenCtx.drawImage(originalCanvas, 0, 0, hiddenCanvas.width, hiddenCanvas.height);

        try {
            var imgData = hiddenCanvas.toDataURL("image/png");
            var link = document.createElement('a');
            link.download = "sociograma_HD_vista_actual.png";
            link.href = imgData;
            document.body.appendChild(link);
            link.click();
            document.body.removeChild(link);
        } catch (error) { alert("Error generando imagen: " + error.message); }
    }

    // EVENTO JAVASCRIPT PARA FIJAR NODO AL SOLTARLO
    setTimeout(function() {
        if (typeof network !== 'undefined') {
            network.on("dragEnd", function (params) {
                if (params.nodes.length > 0) {
                    var nodeId = params.nodes[0];
                    network.body.nodes[nodeId].options.fixed.x = true;
                    network.body.nodes[nodeId].options.fixed.y = true;
                }
            });
        }
    }, 1000);
    </script>
    
    <style>
    .btn-container { position: absolute; top: 10px; right: 10px; z-index: 1000; display: flex; gap: 10px; }
    .btn-action { padding: 8px 16px; border: none; border-radius: 5px; cursor: pointer; font-family: sans-serif; font-weight: bold; font-size: 14px; box-shadow: 0 2px 4px rgba(0,0,0,0.2); color: white; }
    .btn-center { background-color: #555; } .btn-center:hover { background-color: #333; }
    .btn-img { background-color: #8E44AD; } .btn-img:hover { background-color: #732d91; }
    </style>
    
    <div class="btn-container">
        <button onclick="centrarGrafo()" class="btn-action btn-center">🔍 Centrar</button>
        <button onclick="descargarImagenHD()" class="btn-action btn-img">📸 Descargar Imagen HD</button>
    </div>
    """
    return html_str.replace('</body>', f'{script_botones}</body>')

# =========================
# Lógica Principal
# =========================
if 'datos_grafo' not in st.session_state:
    st.session_state['datos_grafo'] = {}
    for c_folder, c_nombre in MAPA_CURSOS.items():
        ruta = os.path.join("respuestas", c_folder)
        st.session_state['datos_grafo'].update(cargar_desde_carpeta(ruta, c_nombre))

st.title("🕸️ Grafo de Sociometría y Análisis Pedagógico")
datos = st.session_state['datos_grafo']

with st.sidebar:
    st.header("💾 Grupos Guardados")
    grupos_existentes = leer_grupos_guardados()
    nombres_grupos = ["-- Ninguno --"] + list(grupos_existentes.keys())
    
    def al_cambiar_grupo():
        for k in list(st.session_state.keys()):
            if k.startswith("8a") or k.startswith("8b") or k.startswith("8c") or k.startswith("all_"):
                del st.session_state[k]

    grupo_seleccionado_nombre = st.selectbox(
        "Cargar un grupo guardado:", 
        nombres_grupos, 
        on_change=al_cambiar_grupo
    )
    
    lista_preseleccion = None
    if grupo_seleccionado_nombre != "-- Ninguno --":
        lista_preseleccion = set(grupos_existentes[grupo_seleccionado_nombre])
        if st.button("🗑️ Eliminar este grupo"):
            eliminar_grupo(grupo_seleccionado_nombre)
            al_cambiar_grupo()
            st.rerun()

    st.markdown("---")
    
    st.header("👥 Selección de Estudiantes")
    seleccionados_totales = []
    for c_nombre in ["8°A", "8°B", "8°C"]:
        nombres = sorted([n for n, d in datos.items() if d['curso'] == c_nombre])
        expandir = (lista_preseleccion and any(n in lista_preseleccion for n in nombres)) or c_nombre == "8°A"
        with st.expander(f"{c_nombre} ({len(nombres)})", expanded=expandir):
            if nombres: 
                key_prefix = c_nombre.lower().replace("°", "").replace(" ", "")
                sel = crear_grilla_checkbox(nombres, key_prefix, lista_preseleccion)
                seleccionados_totales.extend(sel)

    if seleccionados_totales:
        st.markdown("---")
        st.subheader("💾 Guardar Selección Actual")
        nombre_nuevo_grupo = st.text_input("Nombre para el nuevo grupo:")
        if st.button("Guardar Grupo"):
            if nombre_nuevo_grupo:
                guardar_nuevo_grupo(nombre_nuevo_grupo, seleccionados_totales)
                st.success(f"Grupo '{nombre_nuevo_grupo}' guardado.")
                st.rerun()
            else: st.error("Escribe un nombre.")

    st.markdown("---")
    st.subheader("⚙️ Configuración Visual")
    
    # BOTÓN / TOGGLE PARA ACTIVAR O DESACTIVAR DESTACADO DE AISLADOS
    resaltar_aislados = st.toggle("Destacar en rojo estudiantes poco elegidos (≤2 votos)", value=True)

    modo_fisica = st.selectbox(
        "Estilo del Grafo:", 
        ["Arrastre Libre y Fijo (Permanente)", "Espaciado (Recomendado)", "Equilibrado", "Compacto"], 
        index=0
    )
    
    configuraciones_fisica = {
        "Arrastre Libre y Fijo (Permanente)": {"modo": "forceAtlas"},
        "Espaciado (Recomendado)": {"modo": "barnes", "grav": -4000, "spring": 350},
        "Equilibrado": {"modo": "barnes", "grav": -2000, "spring": 200},
        "Compacto": {"modo": "barnes", "grav": -1000, "spring": 100}
    }
    params = configuraciones_fisica[modo_fisica]
    max_ranking = st.slider("Afinidad Máxima a Considerar:", 1, 10, 10)

# --- Renderizado Principal ---
if not datos or not seleccionados_totales:
    st.info("👈 Selecciona alumnos o carga un grupo guardado en el panel izquierdo para comenzar.")
else:
    whitelist = set(seleccionados_totales)
    G = nx.DiGraph()
    mutuas = set()
    
    # Construcción del Grafo NetworkX
    for n, info in datos.items():
        if n in whitelist:
            G.add_node(n, group=info['curso'], title=f"{info['curso']}")
            for dest, rank in info['conexiones'].items():
                if rank <= max_ranking and dest in whitelist:
                    if not G.has_node(dest): G.add_node(dest, group=datos.get(dest, {}).get('curso', 'Desconocido'))
                    es_mutua = False
                    if datos.get(dest, {}).get('conexiones', {}).get(n, 99) <= max_ranking:
                        es_mutua = True
                        mutuas.add(tuple(sorted((n, dest))))
                    G.add_edge(n, dest, weight=rank, mutua=es_mutua)

    in_degrees = dict(G.in_degree())

    # Estructura de Pestañas
    tab_grafo, tab_roles, tab_ficha = st.tabs([
        "🕸️ Vista del Grafo", 
        "🔍 Diagnóstico & Roles Sociométricos", 
        "📋 Ficha del Estudiante & Notas Docentes"
    ])

    # -------------------------------------------------------------
    # PESTAÑA 1: GRAFO INTERACTIVO
    # -------------------------------------------------------------
    with tab_grafo:
        if len(G.nodes()) == 0:
            st.warning("Sin conexiones visibles con los filtros actuales.")
        else:
            net = Network(height="700px", width="100%", bgcolor="white", font_color="black", directed=True)
            colores = {"8°A": "#FFFF00", "8°B": "#90EE90", "8°C": "#ADD8E6"}
            colores_pop = {"8°A": "#FFD700", "8°B": "#32CD32", "8°C": "#1E90FF"}
            
            for n in G.nodes():
                c = G.nodes[n].get('group', 'Desconocido')
                pop = in_degrees.get(n, 0)
                size = 25 + (pop * 5)
                
                # CONDICIONAL: Aplica rojo únicamente si el botón "resaltar_aislados" está activo
                if resaltar_aislados and pop <= 2:
                    color = "#E74C3C"  # Rojo para aislados
                else:
                    color = colores_pop.get(c, "#ccc") if pop >= 3 else colores.get(c, "#eee")
                    
                # Etiqueta visual del nodo
                if pop >= 4:
                    label = f"{n} 👑"
                elif resaltar_aislados and pop <= 2:
                    label = f"{n} ⚠️"
                else:
                    label = n

                net.add_node(
                    n, 
                    label=label, 
                    title=f"{n}\nCurso: {c}\nVotos recibidos: {pop}", 
                    color=color, 
                    size=size, 
                    font={'size': 22, 'face': 'arial', 'strokeWidth': 3, 'strokeColor': 'white', 'color': 'black'}
                )

            dibujadas = set()
            for u, v, d in G.edges(data=True):
                peso_ranking = d.get('weight', 1)
                distancia_resorte = 100 + (peso_ranking * 50)
                
                if d['mutua']:
                    par = tuple(sorted((u, v)))
                    if par not in dibujadas:
                        net.add_edge(
                            u, v, 
                            color="red", 
                            width=5, 
                            length=distancia_resorte * 0.8,
                            arrows={'to': {'enabled': False}}
                        )
                        dibujadas.add(par)
                else:
                    color = "#888888" if peso_ranking == 1 else "#cccccc"
                    net.add_edge(
                        u, v, 
                        color=color, 
                        width=2 if peso_ranking == 1 else 1, 
                        length=distancia_resorte,
                        dashes=True, 
                        arrows={'to': {'enabled': True, 'type': 'vee', 'scaleFactor': 1.5}}
                    )

            if params["modo"] == "forceAtlas":
                net.set_options("""
                var options = {
                  "physics": {
                    "forceAtlas2Based": {
                      "gravitationalConstant": -100,
                      "centralGravity": 0.01,
                      "springLength": 100,
                      "springConstant": 0.08
                    },
                    "maxVelocity": 50,
                    "solver": "forceAtlas2Based",
                    "timestep": 0.35,
                    "stabilization": {
                      "enabled": true,
                      "iterations": 150
                    }
                  },
                  "interaction": {
                    "dragNodes": true,
                    "dragView": true
                  }
                }
                """)
            else:
                net.barnes_hut(
                    gravity=params['grav'], 
                    central_gravity=0.1, 
                    spring_length=params['spring'], 
                    damping=0.09
                )

            with tempfile.NamedTemporaryFile(delete=False, suffix=".html") as tmp:
                net.save_graph(tmp.name)
                with open(tmp.name, 'r', encoding='utf-8') as f:
                    html = inyectar_botones_imagen_hd_estable(f.read())
                
            st.components.v1.html(html, height=730)
            
            c1, c2, c3, c4 = st.columns(4)
            aislados_conteo = len([n for n in G.nodes() if in_degrees.get(n, 0) <= 2])
            c1.metric("Estudiantes Visibles", len(G.nodes()))
            c2.metric("Conexiones Totales", len(G.edges()))
            c3.metric("Relaciones Mutuas", len(mutuas))
            c4.metric("Estudiantes Aislados (≤2 votos)", aislados_conteo)

    # -------------------------------------------------------------
    # PESTAÑA 2: DIAGNÓSTICO DE ROLES SOCIOMÉTRICOS
    # -------------------------------------------------------------
    with tab_roles:
        st.subheader("📊 Análisis para la Distribución Humana de Alumnos")
        st.caption("Inspecciona cada grupo desplegando las secciones. Mantiene la interfaz limpia y fácil de navegar.")
        
        col_pop, col_ais, col_cliq = st.columns(3)
        
        # --- COLUMNA 1: LÍDERES / ESTRELLAS ---
        with col_pop:
            st.markdown("### 👑 Líderes / Estrellas")
            umbral_lideres = st.slider(
                "Mínimo de votos recibidos:", 
                min_value=4, 
                max_value=30, 
                value=4, 
                key="slider_lideres"
            )
            
            estrellas_filtradas = [
                (n, in_degrees.get(n, 0)) 
                for n in G.nodes() 
                if in_degrees.get(n, 0) >= umbral_lideres
            ]
            estrellas_filtradas.sort(key=lambda x: x[1], reverse=True)
            
            if estrellas_filtradas:
                for est, votos in estrellas_filtradas:
                    with st.expander(f"⭐ **{est}** ({votos} votos)"):
                        st.write(f"**Estudiante:** {est}")
                        st.write(f"**Curso de origen:** {datos.get(est, {}).get('curso', 'N/A')}")
                        st.write(f"**Votos recibidos:** {votos}")
            else:
                st.info(f"No hay estudiantes con {umbral_lideres} o más votos.")

        # --- COLUMNA 2: ESTUDIANTES AISLADOS ---
        with col_ais:
            st.markdown("### ⚠️ Estudiantes Aislados")
            st.caption("Recibieron **0, 1 o 2 elecciones**.")
            
            aislados_filtrados = [
                (n, in_degrees.get(n, 0)) 
                for n in G.nodes() 
                if in_degrees.get(n, 0) <= 2
            ]
            aislados_filtrados.sort(key=lambda x: x[1])
            
            if aislados_filtrados:
                for ais, votos in aislados_filtrados:
                    with st.expander(f"⚠️ **{ais}** ({votos} votos)"):
                        st.write(f"**Estudiante:** {ais}")
                        st.write(f"**Curso de origen:** {datos.get(ais, {}).get('curso', 'N/A')}")
                        st.write(f"**Votos recibidos:** {votos}")
            else:
                st.success("No hay alumnos con 2 o menos elecciones.")

        # --- COLUMNA 3: ELECCIONES MUTUAS INTER-CURSO ---
        with col_cliq:
            st.markdown("### 🔄 Mutuas Inter-Curso")
            st.caption("Relaciones mutuas entre diferentes cursos.")
            
            agrupado_mutuas = {}
            for u, v in mutuas:
                curso_u = datos.get(u, {}).get("curso", "")
                curso_v = datos.get(v, {}).get("curso", "")
                
                if curso_u and curso_v and curso_u != curso_v:
                    if u not in agrupado_mutuas:
                        agrupado_mutuas[u] = {"curso": curso_u, "conexiones": []}
                    agrupado_mutuas[u]["conexiones"].append((v, curso_v))
                    
                    if v not in agrupado_mutuas:
                        agrupado_mutuas[v] = {"curso": curso_v, "conexiones": []}
                    agrupado_mutuas[v]["conexiones"].append((u, curso_u))
            
            if agrupado_mutuas:
                estudiantes_ordenados = sorted(
                    agrupado_mutuas.items(), 
                    key=lambda x: len(x[1]["conexiones"]), 
                    reverse=True
                )
                
                for est, info in estudiantes_ordenados:
                    cant_conex = len(info['conexiones'])
                    with st.expander(f"👤 **{est}** ({cant_conex} mutuas inter-curso)"):
                        st.write(f"**Curso de origen:** {info['curso']}")
                        st.write("**Conexiones mutuas:**")
                        for comp, c_comp in info["conexiones"]:
                            st.write(f"- 🔄 **{comp}** *({c_comp})*")
            else:
                st.info("No se encontraron relaciones mutuas inter-curso.")

    # -------------------------------------------------------------
    # PESTAÑA 3: FICHA Y NOTAS DOCENTES
    # -------------------------------------------------------------
    with tab_ficha:
        st.subheader("📋 Expediente Individual y Contextualización Docente")
        
        lista_alumnos_ordenada = sorted(list(G.nodes()))
        if not lista_alumnos_ordenada:
            st.warning("No hay estudiantes seleccionados.")
        else:
            estudiante_sel = st.selectbox("Selecciona un estudiante para inspeccionar:", lista_alumnos_ordenada)
            
            if estudiante_sel:
                col_info, col_notas = st.columns([1, 1])
                
                with col_info:
                    st.markdown(f"### Red Social de: **{estudiante_sel}**")
                    curso_origen = datos.get(estudiante_sel, {}).get("curso", "Desconocido")
                    pop_actual = in_degrees.get(estudiante_sel, 0)
                    
                    st.write(f"**Curso de origen:** {curso_origen}")
                    st.write(f"**Total elecciones recibidas:** {pop_actual}")
                    
                    st.markdown("#### ↗️ Sus Preferencias (a quién eligió):")
                    raw_rank = datos.get(estudiante_sel, {}).get("raw_ranking", {})
                    if raw_rank:
                        rank_ordenado = sorted(raw_rank.items(), key=lambda x: int(x[1]) if str(x[1]).isdigit() else 99)
                        for dest, pos in rank_ordenado:
                            dest_norm = normalizar_nombre(dest)
                            es_mutua = G.has_edge(dest_norm, estudiante_sel) if G.has_node(dest_norm) else False
                            indicador_mutua = "🔴 *(Mutua)*" if es_mutua else ""
                            st.write(f"- **Opción {pos}:** {dest_norm} {indicador_mutua}")
                    else:
                        st.info("No registró elecciones.")

                    st.markdown("#### ↘️ Sus Electores (quiénes lo eligieron):")
                    quienes_eligieron = [u for u, v in G.in_edges(estudiante_sel)]
                    if quienes_eligieron:
                        for q in quienes_eligieron:
                            st.write(f"- {q}")
                    else:
                        st.warning("Nadie en el grupo seleccionado eligió a este estudiante.")

                with col_notas:
                    st.markdown("### 📝 Contexto Humano y Notas Docentes")
                    st.caption("Agrega observaciones cualitativas pedagógicas o socioafectivas que deban considerarse al moverlo de curso.")
                    
                    notas_existentes = leer_notas_docentes()
                    nota_actual = notas_existentes.get(estudiante_sel, "")
                    
                    texto_nota = st.text_area(
                        f"Observaciones pedagógicas para {estudiante_sel}:",
                        value=nota_actual,
                        height=200,
                        key=f"nota_{estudiante_sel}"
                    )
                    
                    if st.button("💾 Guardar Nota Docente"):
                        guardar_nota_docente(estudiante_sel, texto_nota)
                        st.success(f"Nota para {estudiante_sel} guardada exitosamente.")

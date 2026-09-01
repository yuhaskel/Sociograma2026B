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
# INYECCIÓN DE JAVASCRIPT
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
    for c in ["curso1", "curso2", "curso3"]:
        ruta = os.path.join("respuestas", c)
        st.session_state['datos_grafo'].update(cargar_desde_carpeta(ruta, c.replace("curso", "Curso ")))

st.title("🕸️ Grafo de Sociometría y Análisis Pedagógico")
datos = st.session_state['datos_grafo']

with st.sidebar:
    st.header("💾 Grupos Guardados")
    grupos_existentes = leer_grupos_guardados()
    nombres_grupos = ["-- Ninguno --"] + list(grupos_existentes.keys())
    
    def al_cambiar_grupo():
        for k in list(st.session_state.keys()):
            if k.startswith("curso") or k.startswith("all_"):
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
    for c_nombre in ["Curso 1", "Curso 2", "Curso 3"]:
        nombres = sorted([n for n, d in datos.items() if d['curso'] == c_nombre])
        expandir = (lista_preseleccion and any(n in lista_preseleccion for n in nombres)) or c_nombre == "Curso 1"
        with st.expander(f"{c_nombre} ({len(nombres)})", expanded=expandir):
            if nombres: 
                sel = crear_grilla_checkbox(nombres, c_nombre.lower().replace(" ", ""), lista_preseleccion)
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
    modo_fisica = st.selectbox("Estilo del Grafo:", ["Equilibrado", "Espaciado (Recomendado)", "Compacto"], index=1)
    configuraciones_fisica = {
        "Equilibrado": {"grav": -2000, "spring": 200},
        "Espaciado (Recomendado)": {"grav": -4000, "spring": 350},
        "Compacto": {"grav": -1000, "spring": 100}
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

    # Identificación de Roles Sociométricos (Opción 2)
    in_degrees = dict(G.in_degree())
    estrellas = [n for n, pop in in_degrees.items() if pop >= 4]
    aislados = [n for n, pop in in_degrees.items() if pop <= 1]
    
    # Detección de Cliques/Subgrupos cerrados (Grafo no dirigido para componentes)
    G_undirected = G.to_undirected()
    cliques_hallados = [list(c) for c in nx.clique.find_cliques(G_undirected) if len(c) >= 3]

    # Estrcutura de Pestañas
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
            colores = {"Curso 1": "#FFFF00", "Curso 2": "#90EE90", "Curso 3": "#ADD8E6"}
            colores_pop = {"Curso 1": "#FFD700", "Curso 2": "#32CD32", "Curso 3": "#1E90FF"}
            
            for n in G.nodes():
                c = G.nodes[n].get('group', 'Desconocido')
                pop = in_degrees.get(n, 0)
                size = 25 + (pop * 5)
                
                # Resaltado de nodos aislados
                if pop <= 1:
                    color = "#E74C3C" # Rojo para aislados
                else:
                    color = colores_pop.get(c, "#ccc") if pop >= 3 else colores.get(c, "#eee")
                    
                label = f"{n} 👑" if pop >= 4 else (f"{n} ⚠️" if pop <= 1 else n)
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
                if d['mutua']:
                    par = tuple(sorted((u, v)))
                    if par not in dibujadas:
                        net.add_edge(u, v, color="red", width=5, arrows={'to': {'enabled': False}})
                        dibujadas.add(par)
                else:
                    color = "#888888" if d['weight'] == 1 else "#cccccc"
                    net.add_edge(u, v, color=color, width=2 if d['weight']==1 else 1, dashes=True, arrows={'to': {'enabled': True, 'type': 'vee', 'scaleFactor': 1.5}})

            net.barnes_hut(gravity=params['grav'], central_gravity=0.1, spring_length=params['spring'], damping=0.09)

            with tempfile.NamedTemporaryFile(delete=False, suffix=".html") as tmp:
                net.save_graph(tmp.name)
                with open(tmp.name, 'r', encoding='utf-8') as f:
                    html = inyectar_botones_imagen_hd_estable(f.read())
                
            st.components.v1.html(html, height=730)
            
            c1, c2, c3, c4 = st.columns(4)
            c1.metric("Estudiantes Visibles", len(G.nodes()))
            c2.metric("Conexiones Totales", len(G.edges()))
            c3.metric("Relaciones Mutuas", len(mutuas))
            c4.metric("Estudiantes Aislados", len(aislados))

    # -------------------------------------------------------------
    # PESTAÑA 2: DIAGNÓSTICO DE ROLES SOCIOMÉTRICOS (OPCIÓN 2)
    # -------------------------------------------------------------
    with tab_roles:
        st.subheader("📊 Análisis para la Distribución Humana de Alumnos")
        st.markdown("""
        Esta sección permite identificar qué estudiantes requieren una asignación estratégica 
        al momento de formar los nuevos cursos para asegurar la integración y equilibrio social.
        """)
        
        col_pop, col_ais, col_cliq = st.columns(3)
        
        with col_pop:
            st.markdown("### 👑 Líderes / Estrellas")
            st.caption("Estudiantes altamente elegidos (≥4 votos recibidos). Se recomienda distribuirlos equilibradamente entre los nuevos cursos.")
            if estrellas:
                for est in estrellas:
                    votos = in_degrees.get(est, 0)
                    st.success(f"**{est}** — {votos} elecciones recibidas")
            else:
                st.info("No se identificaron líderes prominentes con el filtro actual.")

        with col_ais:
            st.markdown("### ⚠️ Estudiantes Aislados")
            st.caption("Recibieron 0 o 1 elección. Priorizar asignarlos con alguna de sus opciones elegidas o compañeros empáticos.")
            if aislados:
                for ais in aislados:
                    votos = in_degrees.get(ais, 0)
                    st.error(f"**{ais}** — {votos} elecciones recibidas")
            else:
                st.success("No hay alumnos en situación de aislamiento en el grupo seleccionado.")

        with col_cliq:
            st.markdown("### 👥 Subgrupos Cerrados (Cliques)")
            st.caption("Grupos de 3 o más estudiantes estrechamente interconectados. Evaluar si conviene mantenerlos juntos o separarlos.")
            if cliques_hallados:
                for i, clique in enumerate(cliques_hallados, 1):
                    st.warning(f"**Grupo {i}:** {', '.join(clique)}")
            else:
                st.info("No se detectaron subgrupos cerrados significativos.")

    # -------------------------------------------------------------
    # PESTAÑA 3: FICHA Y NOTAS DOCENTES (OPCIÓN 4)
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
                    
                    # Elecciones realizadas por el estudiante
                    st.markdown("#### ↗️ Sus Preferencias (a quién eligió):")
                    raw_rank = datos.get(estudiante_sel, {}).get("raw_ranking", {})
                    if raw_rank:
                        # Ordenar por el valor del ranking (1, 2, 3...)
                        rank_ordenado = sorted(raw_rank.items(), key=lambda x: int(x[1]) if str(x[1]).isdigit() else 99)
                        for dest, pos in rank_ordenado:
                            dest_norm = normalizar_nombre(dest)
                            es_mutua = G.has_edge(dest_norm, estudiante_sel) if G.has_node(dest_norm) else False
                            indicador_mutua = "🔴 *(Mutua)*" if es_mutua else ""
                            st.write(f"- **Opción {pos}:** {dest_norm} {indicador_mutua}")
                    else:
                        st.info("No registró elecciones.")

                    # Quiénes lo eligieron a él/ella
                    st.markdown("#### ↘️ Sus Electores (quiénes lo eligieron):")
                    quienes_eligieron = [u for u, v in G.in_edges(estudiante_sel)]
                    if quienes_eligieron:
                        for q in quienes_eligieron:
                            st.write(f"- {q}")
                    else:
                        st.warning("Nadie en el grupo seleccionado eligió a este estudiante.")

                with col_notas:
                    st.markdown("### 📝 Contexto Humano y Notas Docentes")
                    st.caption("Agrega observaciones cualitativas pedagógicas o socioafectivas (conducta, convivencia, necesidades de apoyo) que deban considerarse al moverlo de curso.")
                    
                    # Cargar nota persistente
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

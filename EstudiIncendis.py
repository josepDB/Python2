import json
import geopandas as gpd
import pandas as pd
import pydeck as pdk
import streamlit as st
import plotly.express as px

st.set_page_config(page_title="Incendis Provincias de España", layout="wide")
st.title("Estudi d'Incendis a Espanya")

# Secció de càrrega de dades
mapa_colors = {"Intencionado":[255, 0, 0], 
               "Rayo":[255, 215, 0], 
               "Accidentes y Negligencias":[0, 0, 255], 
               "Desconocida":[0, 255, 0], 
               "Reproducción":[148, 0, 211]}

#carreguem fitxers
@st.cache_data
def carregar_dades():
  # 1. Llegim dades plot
  try:
    df = pd.read_csv('./dat/Incendis.csv',sep=',')
  except FileNotFoundError:
    st.error("No s'ha trobat un fitxer 'incendis.csv'al directori dat")
  except KeyError as e:
    st.error(f"Error {e}")

  df["color"] = df["causa"].map(mapa_colors)
  df["radi"] = (df["superficie_afectada"] ** 0.5) * 56.41896

  # 1. Llegim dadees estadístiques
  try:
     df_est = pd.read_csv('./dat/IncendisGRF.csv',sep=',')
  except FileNotFoundError:
     st.error("No s'ha trobat un fitxer 'IncendisGRF.csv'al directori dat")
  except KeyError as e:
     st.error(f"Error {e}")
 
  # 1. Llegim i SIMPLIFIQUEM el GeoJSON (passa de ~10MB a ~80KB)
  try:
    gdf = gpd.read_file("./dat/georef-spain-provincia.geojson")
  except FileNotFoundError:
      st.error("No s'ha trobat un fitxer 'georef-spain-provincia.geojson'al directori dat")
  except KeyError as e:
      st.error(f"Error {e}")

  # Conservem només les columnes necessàries per alleugerir encara més
  gdf = gdf[["prov_name", "geometry"]]
  # tolerance=0.01 graus (~1 km de precisió, perfecte per a escala provincial)
  gdf["geometry"] = gdf["geometry"].simplify(
      tolerance=0.01, preserve_topology=True
  )

  # Convertim de nou a diccionari GeoJSON lleuger
  geojson = json.loads(gdf.to_json())

  index_provincies = {
      feat["properties"]["prov_name"]: feat
      for feat in geojson["features"]
      if "prov_name" in feat["properties"]
  }

  return df, df_est, gdf, geojson, index_provincies

# Carreguem fitxers
df_punts, df_est, gdf, geojson_base, index_provincies = carregar_dades()
causes = df_est.causa.unique()
provincies = df_est.provincia.unique()

# Inicialitzem variables
df_filtrat = df_punts   # DataFrame filtrat per la cartografía
df_filt_est = df_est    # DataFrame filtrat per les estadístiques

# Creem 3 pestanyes ficticies
pestanya_activa = st.segmented_control(
    "Navegació",
    ["Cartografía", "Estadístiques", "Informació"],
    #horizontal=True,
    default="Cartografía",
    selection_mode="single",
    key = "Cartografía",
    label_visibility="collapsed", # Amaga el títol "Navegació"
    persist_state = "session"
)

# Generem els controls actius per les pestanyes
with st.sidebar:
    st.header(f"Filtres {pestanya_activa}")
    
    if pestanya_activa == "Cartografía":
        any_a = any_minim = df_punts['any'].min()
        any_b = any_maxim = df_punts['any'].max()

        any_inici, any_fi = st.sidebar.slider(
                "Anys",
                min_value=any_minim,
                max_value=any_maxim,
                value=(any_minim, any_maxim),  # La tupla activa els dos controls (inici i final)
                step=1
            )
        
    elif pestanya_activa == "Estadístiques":
        any_aa = any_min = df_est['any'].min()
        any_bb = any_max = df_est['any'].max()

        any_i, any_f = st.sidebar.slider(
            "Anys",
            min_value=any_min,
            max_value=any_max,
            value=(any_min, any_max),  # La tupla activa els dos controls (inici i final)
            step=1
        )
        if any_i!=any_aa or any_f!=any_bb:
            df_filt_est = df_filt_est[(df_filt_est['any']>=any_i) & (df_filt_est["any"]<=any_f)]
            any_aa = any_i
            any_bb = any_f

        causes_sel = st.sidebar.segmented_control("Causes", causes, selection_mode="multi")
        if causes_sel:
            df_filt_est = df_filt_est[df_filt_est["causa"].isin(causes_sel)]

        prov_sel = st.sidebar.multiselect("Provincies", provincies)
        if prov_sel:
            df_filt_est = df_filt_est[df_filt_est["provincia"].isin(prov_sel)]
    
    elif pestanya_activa == "Informació":
        st.info("Dades amb Llicencia: CC BY 4.0")

if pestanya_activa == "Cartografía":
    st.caption("Incendis de mes de 500He cremades. Sols es mostren els declarats amb coordenades")

    # Creem unes columnes 
    col_mapa, col_llegenda = st.columns([5, 1])

    # Llegim la selecció actual del widget
    estat_mapa = st.session_state.get("mapa_principal", {})
    objectes_clicats = (
        estat_mapa.get("selection", {}).get("objects", {}).get("capa_provincies", [])
    )
    provincies_sel = [
        obj.get("properties", {}).get("prov_name")
        for obj in objectes_clicats
        if obj.get("properties", {}).get("prov_name")
    ]

    # Calculem vista mapa
    if provincies_sel:
        gdf_filtrat = gdf[gdf['prov_name'].isin(provincies_sel)]
        min_lon, min_lat, max_lon, max_lat = gdf_filtrat.total_bounds
        vista_inicial = pdk.data_utils.compute_view([[min_lon, min_lat], [max_lon, max_lat]])
        #vista_inicial = pdk.ViewState(latitude=40.2, longitude=-3.7, zoom=5, pitch=0)
    else:
        vista_inicial = pdk.ViewState(latitude=40.2, longitude=-3.7, zoom=5, pitch=0)

    # Apllquem filtres segons les seleccions de la barra lateral
    if any_inici!=any_a or any_fi!=any_b:
        df_filtrat = df_filtrat[(df_filtrat['any']>=any_inici) & (df_filtrat["any"]<=any_fi)]
        any_a = any_inici
        any_b = any_fi

   # Construïm les capes (sense TileLayer = 0 temps d'espera de xarxa)
    capes = [
        # Per recuperar el fons de carreteres en algun moment, descomentar aquest bloc:
        # pdk.Layer(
        #     "TileLayer",
        #     data="https://cartocdn.com{z}/{x}/{y}.png", # sense @2x pesa 4 cops menys
        #     min_zoom=0,
        #     max_zoom=19,
        #     tile_size=256,
        # ),
        pdk.Layer(
            "GeoJsonLayer",
            geojson_base,
            id="capa_provincies",
            stroked=True,
            filled=True,
            get_fill_color=[240, 242, 246, 255],  # Fons gris molt clar per a les províncies
            get_line_color=[150, 150, 150, 255],  # Línies de frontera suaus
            line_width_min_pixels=1,
            pickable=True,
            auto_highlight=True,
            highlight_color=[0, 120, 255, 60],
        ),
    ]

     # Capa de punts
    df_filtrat2 = df_filtrat.copy()
    df_filtrat2['prov_name'] = "Any: " + df_filtrat['any'].astype(str) + "\nSuperf: " + df_filtrat.superficie_afectada.astype(str)
    capes.append(
        pdk.Layer(
            "ScatterplotLayer",
            df_filtrat2,
            id="capa_punts",
            get_position=["longitud", "latitud"],
            get_color="color",
            get_radius="radi",
            radius_min_pixels=1.5,
            radius_max_pixels=1000,
            pickable=True,
        )
    )

   # Capa només per a les províncies seleccionades
    if provincies_sel:
        geojson_seleccionat = {
            "type": "FeatureCollection",
            "features": [
                index_provincies[nom]
                for nom in provincies_sel
                if nom in index_provincies
            ],
        }
        capes.append(
            pdk.Layer(
                "GeoJsonLayer",
                geojson_seleccionat,
                id="capa_seleccionades",
                stroked=True,
                filled=True,
                get_fill_color=[0, 120, 255, 110],
                get_line_color=[0, 80, 200, 255],
                line_width_min_pixels=2,
                pickable=False,
            )
        )

    mapa = pdk.Deck(
        layers=capes,
        initial_view_state=vista_inicial,
        map_style=None,
        tooltip={
            "text": "{prov_name}"
        },
    )

    # Dibuixem el mapa
    with col_mapa:
        st.pydeck_chart(
            mapa,
            key="mapa_principal",
            on_select="rerun",
            selection_mode="multi-object",
        )

    with col_llegenda:
        st.markdown("Causa")
        # Generem cada element de la llegenda automàticament des del diccionari
        for causa, rgb in mapa_colors.items():
            color_hex = f"rgb({rgb[0]}, {rgb[1]}, {rgb[2]})"
            st.markdown(
                f"""
                    <div style="display: flex; align-items: center; margin-bottom: 10px;">
                        <span style="
                            display: inline-block;
                            width: 16px;
                            height: 16px;
                            border-radius: 50%;
                            background-color: {color_hex};
                            margin-right: 10px;
                            border: 1px solid #444;
                            flex-shrink: 0;
                        "></span>
                        <span style="font-size: 14px; line-height: 1.2;">{causa}</span>
                    </div>
                    """,
                unsafe_allow_html=True,
            )

    # Taula de resultats
    if provincies_sel:
        st.success(f"Províncies seleccionades: {', '.join(provincies_sel)}")
        df_filtrat = df_filtrat[df_filtrat["provincia"].isin(provincies_sel)]
        st.dataframe(df_filtrat.drop(columns=["color", "radi"]).sort_values(['any','provincia','causa']))
    else:
        st.info("Fes clic sobre qualsevol província del mapa per filtrar per províncies.")
        st.dataframe(df_filtrat.drop(columns=["color", "radi"]).sort_values(['any','provincia','causa']))
  
elif pestanya_activa == "Estadístiques":
    # Ensenyem widgets
    m1, m2, m3, m4 = st.columns(4)
    s = df_est.groupby("provincia")["superficie_afectada"].sum()
    m1.metric("Prov. més Superf. cremada", value=s.idxmax(), delta = f"{round(s.max()/1000)} mHe", border=True)
    s = df_est.groupby("any")["superficie_afectada"].sum()
    m2.metric("Any més Superf. cremada", value=s.idxmax(), delta = f"{round(s.max()/1000)} mHe", border=True)
    s = df_est.groupby("causa")["superficie_afectada"].sum()
    m3.metric("Causa més Superf. cremada", value=s.idxmax(), delta = f"{round(s.max()/1000)} mHe", border=True)
    m4.metric("Total Superf. Cremada", value=f"{round(df_est.superficie_afectada.sum()/1000)} mHe", delta = "entre 1968-2021", border=True)

    df_fig1 = df_filt_est.groupby(['provincia', 'causa'], as_index=False)['superficie_afectada'].sum()
    fig1 = px.bar(df_fig1, x="provincia", y="superficie_afectada", color="causa", title="Superficia Cremada per provincia i causa (He)",
        color_discrete_sequence=px.colors.qualitative.Bold, # Altres opcions: Vivid, Set1, Dark24
        template='plotly_white',
        labels={
                'provincia': 'Província',
                'superficie_afectada': 'Superfície afectada',
                'causa': 'Causa'}
    )
    st.plotly_chart(fig1, width='stretch')

     # Creem unes columnes 
    col1, col2 = st.columns(2)

    with col1:
        df_fig2 = df_filt_est.groupby('any').sum().reset_index()
        fig2 = px.line(df_fig2, x="any", y="superficie_afectada", title='Superficie cremada al llarg dels anys (He)')
        st.plotly_chart(fig2, width='stretch')

        df_fig2b = df_filt_est.groupby(['any','provincia'])['superficie_afectada'].sum().reset_index()
        fig2b = px.line(df_fig2b, x="any", y="superficie_afectada", color="provincia", markers=True, title='Superficie provs. cremada al llarg dels anys (He)')
        st.plotly_chart(fig2b, width='stretch')

    with col2:
        fig3 = px.pie(df_filt_est, values='superficie_afectada', names='causa', title='Superficie afectada segons causa (He)', color_discrete_sequence=px.colors.sequential.RdBu)
        st.plotly_chart(fig3, width='stretch')

        fig4 = px.pie(df_filt_est, values='superficie_afectada', names='provincia', title='Superficie afectada per provincia (He)', color_discrete_sequence=px.colors.sequential.RdBu)
        st.plotly_chart(fig4, width='stretch')

    df_fig5 = df_filt_est[['provincia','causa','superficie_afectada']]
    df_fig5 = df_fig5.groupby(['provincia','causa']).sum().reset_index()
    fig5 = px.treemap(
        df_fig5,
        path=["provincia", "causa"],  # Niveles de la jerarquía
        values="superficie_afectada",                     # Tamaño de cada bloque
        color="causa",                      # Color según el valor (opcional)
        #color_continuous_scale="Blues",
        color_discrete_sequence=px.colors.sequential.RdBu,
        title="Distribució d'incendios per provincia i causa",
    )
    st.plotly_chart(fig5, use_container_width=True)

    st.dataframe(df_filt_est.sort_values(['any','provincia','causa']))    


elif pestanya_activa == "Informació":

    st.caption('Les dades fins 2015 inclòs son totals. A partir de 2016 sols es presenten dades dels GIF (Grans Incendis Forestals)')
    st.divider()
    st.caption('Fonts Dades Incendis:')
    st.markdown('[Ministerio para la Transición Ecológica y el Reto Demográfico](https://www.miteco.gob.es/es/biodiversidad/temas/incendios-forestales/estadisticas-datos.html)')
    st.markdown('[KAGGLE - Spain Wildfires](https://www.kaggle.com/datasets/patrilc/wildfirespain?resource=download)')
    st.divider()
    st.caption('Fonts geografía:')
    st.markdown('[Centro de descargas del Instituto Geográfico Nacional](https://centrodedescargas.cnig.es/CentroDescargas/home)')
    st.markdown('[Huwise/OpendataSoft](https://public.opendatasoft.com/explore/assets/georef-spain-provincia/export/)')
    st.divider()
    st.link_button('Licencia: CC BY 4.0','https://creativecommons.org/licenses/by/4.0/')
    st.divider()
    st.caption("Altres fonts d'interés:")
    st.markdown('[CIVIO](https://datos.civio.es/dataset/todos-los-incendios-forestales/)')
    st.markdown('[Sistema Europeo de Información sobre Incendios Forestales (EFFIS)](https://climate-adapt.eea.europa.eu/es/metadata/portals/effis-european-forest-fire-data-center)')
    st.markdown('[Sistema Mundial de Información sobre Incendios Forestales (GWIS)](https://gwis.jrc.ec.europa.eu/gwis-es)')
    
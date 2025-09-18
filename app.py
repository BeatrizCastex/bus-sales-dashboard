import streamlit as st
from neo4j import GraphDatabase
import pandas as pd
from pyvis.network import Network
import streamlit.components.v1 as components
import plotly.express as px
from datetime import date
from pandas.api.types import CategoricalDtype
import os

# ---------------- 1. CONFIGURAÇÕES ------------
NEO4J_URI = os.getenv("NEO4J_URI", "bolt://localhost:7687")
NEO4J_USER = os.getenv("NEO4J_USER", "neo4j")
NEO4J_PASS = os.getenv("NEO4J_PASS", "password")


# --------- 2. CONEXÃO & FUNÇÕES NEO4J ----------
@st.cache_resource
def get_driver():
    """Establishes a connection to the Neo4j database."""
    return GraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USER, NEO4J_PASS))

def fetch_graph_data(tx, max_value, cluster_id, company_id, start_date, end_date, locations):
    """Fetches a filtered graph from Neo4j."""
    query = f"""
    MATCH (c:Client)-[r:PURCHASE_TICKET]->(t:Trip)
    OPTIONAL MATCH (t)<-[:OFFERS]-(co:Company)
    OPTIONAL MATCH (t)-[:IS_ORIGIN]->(o:Place)
    OPTIONAL MATCH (t)-[:WITH_DESTINATION]->(d:Place)
    WHERE r.total_sum_purchase <= $max_value
    {"AND c.cluster = $cluster_id" if cluster_id is not None else ""}
    {"AND co.id_company = $company_id" if company_id else ""}
    {"AND date(r.date_purchase) >= date($start_date)" if start_date else ""}
    {"AND date(r.date_purchase) <= date($end_date)" if end_date else ""}
    {"AND (o.id_place IN $locations OR d.id_place IN $locations)" if locations else ""}
    RETURN c.id_client AS client_id,
           c.cluster AS cluster,
           t.id_trip AS trip_id,
           co.id_company AS company_id,
           o.id_place AS origin,
           d.id_place AS destination,
           r.total_sum_purchase AS sales_value
    LIMIT 1000
    """
    params = {
        "max_value": max_value,
        "cluster_id": cluster_id,
        "company_id": company_id,
        "start_date": str(start_date),
        "end_date": str(end_date),
        "locations": locations
    }
    return list(tx.run(query, params))

def fetch_cluster_metrics(tx, start_date, end_date, locations, company_id):
    query = f"""
    MATCH (c:Client)
    WHERE c.cluster IS NOT NULL
    OPTIONAL MATCH (c)-[p:PURCHASE_TICKET]->(t:Trip)
    OPTIONAL MATCH (t)<-[:OFFERS]-(co:Company)
    OPTIONAL MATCH (t)-[:IS_ORIGIN]->(o:Place)
    OPTIONAL MATCH (t)-[:WITH_DESTINATION]->(d:Place)
    WHERE p.total_sum_purchase IS NOT NULL
    {"AND date(p.date_purchase) >= date($start_date)" if start_date else ""}
    {"AND date(p.date_purchase) <= date($end_date)" if end_date else ""}
    {"AND (o.id_place IN $locations OR d.id_place IN $locations)" if locations else ""}
    {"AND co.id_company = $company_id" if company_id else ""}
    WITH c.cluster AS cluster,
         c.id_client AS client,
         count(p) AS n_purchases,
         sum(p.total_sum_purchase) AS total_spend
    WHERE total_spend IS NOT NULL
    RETURN cluster,
           avg(total_spend) AS avg_total_spend,
           avg(n_purchases) AS avg_n_purchases
    ORDER BY cluster
    """
    params = {
        "start_date": str(start_date),
        "end_date": str(end_date),
        "locations": locations,
        "company_id": company_id
    }
    return list(tx.run(query, params))

def fetch_all_companies(tx):
    query = """
    MATCH (co:Company)
    RETURN DISTINCT co.id_company AS company
    ORDER BY company
    """
    return [row["company"] for row in list(tx.run(query))]

def fetch_all_places(tx):
    query = """
    MATCH (p:Place)
    RETURN DISTINCT p.id_place AS place
    ORDER BY place
    """
    return [row["place"] for row in list(tx.run(query))]

def fetch_sales_per_destination(tx, start_date, end_date, locations, company_id):
    query = f"""
    MATCH (:Client)-[r:PURCHASE_TICKET]->(t:Trip)-[:WITH_DESTINATION]->(d:Place)
    OPTIONAL MATCH (t)<-[:OFFERS]-(co:Company)
    OPTIONAL MATCH (t)-[:IS_ORIGIN]->(o:Place)
    WHERE d.id_place IS NOT NULL
    {"AND date(r.date_purchase) >= date($start_date)" if start_date else ""}
    {"AND date(r.date_purchase) <= date($end_date)" if end_date else ""}
    {"AND (o.id_place IN $locations OR d.id_place IN $locations)" if locations else ""}
    {"AND co.id_company = $company_id" if company_id else ""}
    RETURN d.id_place AS destination,
           sum(r.total_sum_purchase) AS total_sales
    ORDER BY total_sales DESC
    LIMIT 20
    """
    params = {
        "start_date": str(start_date),
        "end_date": str(end_date),
        "locations": locations,
        "company_id": company_id
    }
    return list(tx.run(query, params))

def fetch_sales_by_time(tx, start_date, end_date, locations, company_id):
    query = f"""
    MATCH (:Client)-[r:PURCHASE_TICKET]->(t:Trip)
    OPTIONAL MATCH (t)<-[:OFFERS]-(co:Company)
    OPTIONAL MATCH (t)-[:IS_ORIGIN]->(o:Place)
    OPTIONAL MATCH (t)-[:WITH_DESTINATION]->(d:Place)
    WHERE r.total_sum_purchase IS NOT NULL
    {"AND date(r.date_purchase) >= date($start_date)" if start_date else ""}
    {"AND date(r.date_purchase) <= date($end_date)" if end_date else ""}
    {"AND (o.id_place IN $locations OR d.id_place IN $locations)" if locations else ""}
    {"AND co.id_company = $company_id" if company_id else ""}
    RETURN r.date_purchase AS date,
           r.total_sum_purchase AS sales
    """
    params = {
        "start_date": str(start_date),
        "end_date": str(end_date),
        "locations": locations,
        "company_id": company_id
    }
    return list(tx.run(query, params))

# --------- 3. UI STREAMLIT ---------
st.set_page_config(page_title="Bus Sales Dashboard", layout="wide")
st.title("🚌 Dashboard de Vendas e Clusters de Clientes")

driver = get_driver()

with st.sidebar:
    st.header("Filtrar e Explorar")

    today = date.today()
    start_date = st.date_input("Data de Início", value=today.replace(day=1))
    end_date = st.date_input("Data de Fim", value=today)

    all_places = fetch_all_places(driver.session())
    location_filter = st.multiselect("Filtrar por Localidade", options=all_places)

    all_clusters = [None, 0, 1, 2, 3, 4]
    cluster_filter = st.selectbox("Selecione o Cluster", options=all_clusters, format_func=lambda x: "Todos" if x is None else f"Cluster {x}")

    all_companies = [None] + fetch_all_companies(driver.session())
    company_filter = st.selectbox("Selecione a Companhia", options=all_companies, format_func=lambda x: "Todas" if x is None else x)

    max_value_filter = st.slider("Valor Máximo da Venda", min_value=0, max_value=500, value=250, step=10)
    st.info("💡 Arraste os filtros para atualizar o gráfico e os dados.")


# --------- 4. SEÇÃO DO GRAFO INTERATIVO ----------
st.subheader("Visualização do Grafo de Vendas")
st.markdown("Explore as conexões entre clientes, viagens e empresas. Pontos da mesma cor pertencem ao mesmo cluster.")

with driver.session() as session:
    graph_data_records = session.execute_read(fetch_graph_data, max_value=max_value_filter, cluster_id=cluster_filter, company_id=company_filter, start_date=start_date, end_date=end_date, locations=location_filter)

graph_df = pd.DataFrame([dict(row) for row in graph_data_records])

if not graph_df.empty:
    net = Network(height="600px", width="100%", bgcolor="#222222", font_color="white", cdn_resources='local')

    clusters = graph_df['cluster'].dropna().unique()
    colors = {cluster: f"hsl({cluster*60},70%,50%)" for cluster in clusters}

    for _, row in graph_df.iterrows():
        client = row["client_id"]
        cluster = row["cluster"]
        color = colors.get(cluster, "#999999")
        net.add_node(client, label=str(client), color=color, shape="dot", title=f"Client: {client}\nCluster: {cluster}")

        net.add_node(row["trip_id"], label=str(row["trip_id"]), color="#6baed6", shape="ellipse", title=f"Trip: {row['trip_id']}")
        net.add_edge(client, row["trip_id"], value=row["sales_value"] or 1)

        if pd.notna(row["company_id"]):
            net.add_node(row["company_id"], label=str(row["company_id"]), color="#31a354", shape="box", title=f"Company: {row['company_id']}")
            net.add_edge(row["company_id"], row["trip_id"])
        
        if pd.notna(row["origin"]):
            net.add_node(row["origin"], label=str(row["origin"]), color="#fdae6b", shape="triangle", title=f"Origin: {row['origin']}")
            net.add_edge(row["origin"], row["trip_id"])
        
        if pd.notna(row["destination"]):
            net.add_node(row["destination"], label=str(row["destination"]), color="#fc9272", shape="triangle", title=f"Dest: {row['destination']}")
            net.add_edge(row["trip_id"], row["destination"])

    net.save_graph("graph.html")
    with open("graph.html", "r", encoding="utf-8") as f:
        html_string = f.read()

    components.html(html_string, height=600)
else:
    st.warning("No data matches the selected filters. Try adjusting the filters.")


# --------- 5. SEÇÃO DE INSIGHTS E GRÁFICOS ----------
st.subheader("Análise de Clusters e Vendas")
col1, col2 = st.columns(2)

with driver.session() as session:
    cluster_metrics = session.execute_read(fetch_cluster_metrics, start_date=start_date, end_date=end_date, locations=location_filter, company_id=company_filter)
    cluster_metrics_df = pd.DataFrame([dict(row) for row in cluster_metrics])
    
    sales_by_time = session.execute_read(fetch_sales_by_time, start_date=start_date, end_date=end_date, locations=location_filter, company_id=company_filter)
    sales_by_time_df = pd.DataFrame([dict(row) for row in sales_by_time])
    sales_by_time_df['date'] = pd.to_datetime(sales_by_time_df['date'])

if not cluster_metrics_df.empty:
    with col1:
        st.markdown("##### Média de Gastos por Cluster")
        fig_spend = px.bar(
            cluster_metrics_df,
            x="cluster",
            y="avg_total_spend",
            color="cluster",
            title="Média de Gasto Total",
            labels={"cluster": "Cluster", "avg_total_spend": "Gasto Médio Total"},
        )
        st.plotly_chart(fig_spend)

    with col2:
        st.markdown("##### Média de Compras por Cluster")
        fig_purchases = px.bar(
            cluster_metrics_df,
            x="cluster",
            y="avg_n_purchases",
            color="cluster",
            title="Média de Número de Compras",
            labels={"cluster": "Cluster", "avg_n_purchases": "Número Médio de Compras"},
        )
        st.plotly_chart(fig_purchases)
else:
    st.info("Nenhum dado de métrica de cluster disponível. Tente ajustar os filtros.")

# Gráficos de vendas por tempo
st.markdown("##### Vendas ao Longo do Tempo")
col3, col4 = st.columns(2)
if not sales_by_time_df.empty:
    sales_by_time_df['month'] = sales_by_time_df['date'].dt.strftime('%Y-%m')
    sales_by_month = sales_by_time_df.groupby('month')['sales'].sum().reset_index()
    
    with col3:
        fig_month = px.bar(
            sales_by_month,
            x="month",
            y="sales",
            title="Total de Vendas por Mês",
            labels={"month": "Mês", "sales": "Total de Vendas"},
        )
        st.plotly_chart(fig_month)

    sales_by_time_df['weekday'] = sales_by_time_df['date'].dt.day_name(locale='pt_BR.UTF-8')
    weekday_order = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday']
    sales_by_weekday = sales_by_time_df.groupby('weekday')['sales'].sum().reindex(weekday_order, fill_value=0).reset_index()
    sales_by_weekday['weekday'] = sales_by_weekday['weekday'].map({
        'Monday': 'Segunda-feira', 'Tuesday': 'Terça-feira', 'Wednesday': 'Quarta-feira',
        'Thursday': 'Quinta-feira', 'Friday': 'Sexta-feira', 'Saturday': 'Sábado', 'Sunday': 'Domingo'
    })

    with col4:
        fig_weekday = px.bar(
            sales_by_weekday,
            x="weekday",
            y="sales",
            title="Total de Vendas por Dia da Semana",
            labels={"weekday": "Dia da Semana", "sales": "Total de Vendas"},
        )
        st.plotly_chart(fig_weekday)
else:
    st.info("Nenhum dado de vendas por tempo disponível. Tente ajustar os filtros.")


# Gráfico de top destinos
st.markdown("##### Top 20 Destinos por Vendas")
with driver.session() as session:
    sales_data = session.execute_read(fetch_sales_per_destination, start_date=start_date, end_date=end_date, locations=location_filter, company_id=company_filter)
    sales_df = pd.DataFrame([dict(row) for row in sales_data])

if not sales_df.empty:
    fig_dest = px.bar(sales_df, x="destination", y="total_sales", title="Top 20 Destinos por Vendas")
    st.plotly_chart(fig_dest, use_container_width=True)
else:
    st.info("Nenhum dado de vendas por destino disponível. Tente ajustar os filtros.")
    
# ------ Sidebar ------
st.sidebar.header("Sobre este Dashboard")
st.sidebar.info(
    "Este dashboard mostra clientes segmentados por comportamento, viagens, companhias e destinos.\n"
    "- **Clusters:** Cores diferentes no gráfico representam clusters de clientes.\n"
    "- **Nós:** Clique nos nós no gráfico para ver mais detalhes e interagir.\n"
    "- **Gráficos:** Os gráficos de barra mostram métricas comportamentais dos clusters e os destinos mais populares."
)

driver.close()
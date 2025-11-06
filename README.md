#  Dashboard de Vendas de Passagens

Este é um **dashboard interativo em Streamlit** conectado ao banco de dados **Neo4j**, que permite explorar:
- Clusters de clientes
- Vendas por destino
- Relações entre clientes, viagens, empresas e locais

O objetivo é fornecer uma ferramenta acessível para representantes de vendas e equipes de marketing tomarem **decisões baseadas em dados**.

---

## Como rodar localmente

1. Clone este repositório:
   ```bash
   git clone https://github.com/SEU_USUARIO/bus-sales-dashboard.git
   cd bus-sales-dashboard

    Crie um ambiente virtual (opcional mas recomendado):

python -m venv venv
source venv/bin/activate   # Linux/Mac
venv\Scripts\activate      # Windows

Instale as dependências:

pip install -r requirements.txt

Crie o arquivo .streamlit/secrets.toml:

NEO4J_URI = "bolt://seu-servidor:7687"
NEO4J_USER = "neo4j"
NEO4J_PASS = "sua_senha"

Rode o Streamlit:

    streamlit run app.py


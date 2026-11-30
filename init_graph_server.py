from railwaygraphrag import RailwayGraphRAG
from config.config_loader import configs

NEO4J_URI = configs["graph"].uri
NEO4J_AUTH = (configs["graph"].user, configs["graph"].password)

def init_graph_server():
    rag = RailwayGraphRAG(NEO4J_URI, NEO4J_AUTH, init_schema=True)
    rag.close()
    print(f"init graph server done")

if __name__ == "__main__":
    init_graph_server()

import requests
from neo4j import GraphDatabase

# 1. Neo4j Bağlantı Bilgileri
NEO4J_URI = "neo4j://127.0.0.1:7687"
NEO4J_USER = "neo4j"
NEO4J_PASS = "Temel1975"  # Neo4j kurulumunda belirlediğiniz şifre

# 2. Örnek Gerçek STIX 2.1 JSON Verisi (MITRE ATT&CK Enterprise CTI Reposundan)
STIX_URL = "https://raw.githubusercontent.com/mitre/cti/master/enterprise-attack/enterprise-attack.json"

class STIXIngestor:
    def __init__(self, uri, user, password):
        self.driver = GraphDatabase.driver(uri, auth=(user, password))

    def close(self):
        self.driver.close()

    def process_stix_bundle(self, bundle):
        with self.driver.session() as session:
            objects = bundle.get("objects", [])
            print(f"Toplam {len(objects)} STIX nesnesi işleniyor...")

            for obj in objects:
                obj_type = obj.get("type")
                obj_id = obj.get("id")
                name = obj.get("name", "Bilinmeyen")

                # STIX Domain Objects (SDO) Düğümlerini Oluşturma
                if obj_type == "intrusion-set": # Threat Actor karşılığı
                    session.run("MERGE (t:ThreatActor {id: $id}) SET t.name = $name", id=obj_id, name=name)
                elif obj_type == "malware":
                    session.run("MERGE (m:Malware {id: $id}) SET m.name = $name", id=obj_id, name=name)
                elif obj_type == "attack-pattern": # Indicator / Technique karşılığı
                    session.run("MERGE (i:Indicator {id: $id}) SET i.name = $name", id=obj_id, name=name)

                # STIX Relationship Objects (SRO) İlişkilerini Bağlama
                elif obj_type == "relationship":
                    rel_type = obj.get("relationship_type").upper().replace("-", "_")
                    source_id = obj.get("source_ref")
                    target_id = obj.get("target_ref")

                    query = f"""
                    MATCH (a {{id: $source_id}})
                    MATCH (b {{id: $target_id}})
                    MERGE (a)-[r:{rel_type}]->(b)
                    """
                    session.run(query, source_id=source_id, target_id=target_id)

if __name__ == "__main__":
    print("MITRE ATT&CK STIX verisi indiriliyor...")
    response = requests.get(STIX_URL)
    stix_data = response.json()

    ingestor = STIXIngestor(NEO4J_URI, NEO4J_USER, NEO4J_PASS)
    ingestor.process_stix_bundle(stix_data)
    ingestor.close()
    print("ETL Aktarımı Başarıyla Tamamlandı!")
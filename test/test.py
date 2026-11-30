import json
from collections import Counter, defaultdict


def open_triples_data(input_path = "../merged_result.json"):
    with open(input_path, "r", encoding="utf-8") as f:
        datas = json.load(f)

    count_relation_all = defaultdict(int)
    chunk_ids = 1
    for data in datas:
        triples = data["triples"]
        data["worker_type"] = "动车组司机"
        data["worker_ids"] = [123]
        count_relation = defaultdict(int)
        item_num = 0
        for item in triples:
            item_num += 1
            item["chunk_ids"] = [chunk_ids]
            if item_num % 3 == 0:
                chunk_ids += 1
            count_relation[f"{item["head_type"]}\t{item["relation"]}\t{item["tail_type"]}"] += 1
            count_relation_all[f"{item["head_type"]}\t{item["relation"]}\t{item["tail_type"]}"] += 1
        if item_num < 3:
            chunk_ids += 1

        # data["count_relation"] = sorted(count_relation.items(), key=lambda x:x[1], reverse=True)
    
    with open("relations_count.txt", "w", encoding="utf8") as f:
        for key, value in count_relation_all.items():
            f.write(key+"\t"+str(value)+"\n")

    with open("triple_add_worker_chunk.json", "w", encoding="utf8") as f:
        json.dump(datas, f, ensure_ascii=False, indent=2)

    return datas

if __name__ == "__main__":
    datas = open_triples_data()
    print(datas[:2])
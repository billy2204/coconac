"""Compile an offline Memer snapshot into a private ESP32 passage index."""
from pathlib import Path
import argparse, gzip, hashlib, json, re, struct, unicodedata, collections

DOCS = "uit-lich-su-thanh-lap vih-exhibition vnu-directory vnu-faculty vnu-hub vnu-overview vnu-verified".split()
SCHOOLS = "hcmut hcmus hcmussh hcmiu uit uel agu uhs".split()
SCHOOL_CODES = "QSB QST QSX QSQ QSC QSK QSA QSY".split()
LIMIT = 0x250000


def load(path):
    meta = json.loads(path.read_bytes())
    raw = path.with_name("knowledge.json")
    data = raw.read_bytes() if raw.exists() else gzip.decompress(path.with_name("knowledge.json.gz").read_bytes())
    if len(data) != meta["raw_bytes"] or hashlib.sha256(data).hexdigest() != meta["sha256"]:
        raise ValueError("Snapshot digest mismatch")
    db = json.loads(data)
    if db["format"] != "memer-knowledge-export-v1" or meta["format"] != db["format"]:
        raise ValueError("Unknown export format")
    for k in ("documents","segments","entities","edges","mentions"):
        if len(db[k]) != meta["counts"][k]:
            raise ValueError("Counts disagree")
    docs = {r["id"]: r["text"] for r in db["documents"]}
    if set(docs) != set(DOCS) or len(db["segments"])>65535:
        raise ValueError("Recheck source profiles before indexing")
    for s in db["segments"]:
        if s["text"] != docs[s["document_id"]][s["start"]:s["end"]]:
            raise ValueError("Segment not present in source")
    return db


def words(s):
    s = unicodedata.normalize("NFD", s.lower().replace("đ","d"))
    return re.findall("[a-z0-9]+", "".join(c for c in s if not unicodedata.combining(c)))


def key(word):
    h = 2166136261
    for c in word.encode("ascii"):
        h = (h ^ c)*16777619 & 0xffffffff
    return h


def pieces(t):
    # Split concatenated directory entries as well as ordinary prose.
    for r in re.split(r"\n+|(?<!TP\.)(?<!TS\.)(?<!GS\.)(?<!ThS\.)(?<=\.) *(?=[A-ZĐÀ-Ỹ][a-zà-ỹ])|(?=\[VNUHCM-)",t):
        r = re.sub(r"\s+", " ", r.strip(" \t*-#|").replace("**","").replace(chr(96),""))
        if not r or re.search(r"@|(?:\d[\s.()-]*){9}|^POC|^Nguồn|^Hướng dẫn|^Metadata|^https?://|^(?:chunk_id|entity|topic|sub_topic|updated):",r,re.I):
            continue
        while len(r.encode()) > 630:
            cut=r[:440].rfind("; ")
            if cut<90 or len(r[:cut].encode())>630:
                cut=r[:340].rfind(" ")
            if cut<1:
                break
            yield r[:cut].strip()
            r=r[cut:].lstrip("; ")
        if len(r.encode())<=630:
            yield r


def passages(db):
    for idx,s in enumerate(db["segments"]):
        d=DOCS.index(s["document_id"])
        t=s["text"]
        scope="vnu"
        pri=1
        heading=""
        if d==0:
            scope,pri="uit",10
            t=t.split("Nguồn")[0]
            t=t[t.find("\n"):]
        if d==1:
            pat=r"^## (VIH-\d+) — (.*)"
            m=re.search(pat,t,re.M)
            if not m or "### Tóm tắt để trả lời" not in t:
                continue
            title=m[2]
            desc=t.split("### Tóm tắt để trả lời",1)[1].split("###")[0].strip()
            aliases=re.search("Từ khóa/tên tra cứu: (.*)",t)
            heading=title+" "+(aliases[1] if aliases else "")
            scope=m[1].lower().replace("-","")
            t=m[1]+" — "+title+". "+desc
            pri=8
        if d==3:
            m=re.match(r"\[CHUNK: ([A-Z]+)-",t)
            if m and m[1] in SCHOOL_CODES:
                scope=SCHOOLS[SCHOOL_CODES.index(m[1])]
            t=re.sub(r"^.*?verified_date=\d{2}/\d{2}/\d{4}","",t,count=1)
        if d in (4,6):
            if "Vector DatabaseTrung tâm" in t:
                t="Trung tâm"+t.split("Vector DatabaseTrung tâm",1)[1]
            scope="vih"
            pri=10 if d==6 else 3
            if d==6:
                # Keep caveats alongside dates and amounts, omit source links.
                t="\n".join(re.split(r" Nguồn",x)[0] for x in t.splitlines())
        if d==5:
            m=re.match(r"### \[Chunk (\d+)\]",t)
            if not m:
                continue
            n=int(m[1])
            pri=7 if n!=3 else 2
            if 6<=n<=13:
                scope=SCHOOLS[n-6]
            t=t[t.find("\n"):]
        if d in (0,1,6):
            rows=[r.split("Địa chỉ để xác nhận")[0].strip() for r in t.splitlines() if r.strip()]
        else:
            rows=pieces(t)
        for r in rows:
            if len(r.encode())>820 or re.search(r"@|(?:\d[\s.()-]*){9}|^POC\b", r, re.I):
                continue
            if len(words(r))<3:
                continue
            tags=heading
            rank=pri
            if d==0:
                tags+=" cong nghe thong tin"
            if d==4 and "2275/QĐ-ĐHQG" in r and "công lập" in r:
                rank=13
                tags+=" gioi thieu"
            if d==5 and n==1 and r.startswith("Loại hình"):
                tags+=" gioi thieu"
            if d==5 and 6<=n<=13 and r.startswith("Tên đầy đủ"):
                tags+=" gioi thieu"
            if d==5 and r.startswith(("Giám đốc","Hiệu trưởng","Ngày thành lập")):
                rank+=3
            if d==6 and r.startswith("Nhà giáo"):
                scope="vnu"
            elif d==6:
                scope="vih"
            if d==6 and "tòa nhà" in r.lower():
                tags+=" toa nha"
            if d==6 and "Hội trường" in r:
                tags+=" bao nhieu nguoi"
            if d==6 and "2275/QĐ-ĐHQG" in r:
                rank=15
            if d==5 and n==1 and r.startswith("Trụ sở"):
                tags+=" dia chi"
                rank=14
            if d==0 and "thành lập ngày" in r:
                rank+=2
            yield d,idx,scope,rank,r,tags


def build(db):
    blob=bytearray()
    counts=collections.Counter()
    seen=set()
    for d,idx,scope,rank,text,tags in passages(db):
        if (scope,text) in seen: continue
        seen.add((scope,text))
        raw=text.encode()
        terms=words(text+" "+tags)
        codes=[key(w) for w in terms]
        blob+=struct.pack("<IHBBHH",key(scope),idx,d,rank,len(codes),len(raw))
        blob+=struct.pack("<%dI"%len(codes),*codes)+raw
        blob+=bytes(-len(blob)%4)
        counts[DOCS[d]]+=1
    if len(counts)!=7 or counts["vih-exhibition"]!=24 or len(blob)>LIMIT:
        raise ValueError((len(blob),counts))
    return blob,counts


if __name__=="__main__":
    ap=argparse.ArgumentParser()
    ap.add_argument("manifest",type=Path)
    ap.add_argument("output",type=Path)
    ap.add_argument("header",type=Path)
    args=ap.parse_args()
    data,counts=build(load(args.manifest))
    args.output.write_bytes(data)
    h=hashlib.sha256(data)
    args.header.write_text("#pragma once\nconstexpr unsigned kbSize=%d;\nconstexpr unsigned char kbHash[]={%s};\n"%(len(data),",".join(map(str,h.digest()))))
    print(len(data),h.hexdigest(),sum(counts.values()),counts)

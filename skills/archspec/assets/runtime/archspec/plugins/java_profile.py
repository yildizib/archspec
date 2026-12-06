"""Java source, target and release profile resolution."""
from pathlib import Path
from ..core import SpecError

def release_value(value):
    if value is None: return None
    value=str(value)
    if value.startswith("1."): value=value[2:]
    if not value.isascii() or not value.isdigit() or not 7<=int(value)<=99:
        raise SpecError("java release must be an integer target, e.g. 8, 17, 21")
    return int(value)

def pom_release(path):
    from xml.etree import ElementTree as ET
    try: doc=ET.parse(path).getroot()
    except (OSError,ET.ParseError) as e: raise SpecError("cannot read Maven POM for Java release") from e
    for node in doc.iter(): node.tag=node.tag.rsplit("}",1)[-1]
    return document_release(doc)

def document_profile(doc):
    props={x.tag:x.text.strip() for x in doc.findall("./properties/*") if x.text}
    plugin=doc.find("./build/plugins/plugin[artifactId='maven-compiler-plugin']")
    def val(key):
        raw=(plugin.findtext("configuration/"+key) if plugin is not None else None) or props.get("maven.compiler."+key)
        if raw:
            raw=raw.strip()
            if raw.startswith("${") and raw.endswith("}"):raw=props.get(raw[2:-1],"")
            if raw:return release_value(raw)
        return None
    release=val("release")
    return {"release":release,"source":None if release else val("source"),"target":None if release else val("target")}

def document_release(doc):
    # Legacy query helper, not used to select compiler flags.
    p=document_profile(doc)
    return p["release"] or p["target"] or p["source"]

def pom_profile(path):
    from xml.etree import ElementTree as ET
    try:doc=ET.parse(path).getroot()
    except (OSError,ET.ParseError) as e:raise SpecError("cannot read Maven POM for Java profile") from e
    for node in doc.iter():node.tag=node.tag.rsplit("}",1)[-1]
    return document_profile(doc)

def compilation_profile(c):
    keys={"release","source","target"}
    profile={k:release_value(c.get(k)) for k in keys}
    origin="explicit" if keys & c.keys() else "jdk-default"
    if not keys & c.keys() and c.get("project_dir") and (Path(c["project_dir"])/"pom.xml").is_file():
        profile=pom_profile(Path(c["project_dir"])/"pom.xml")
        if any(v is not None for v in profile.values()):origin="pom.xml"
    if profile["release"] is not None and (profile["source"] is not None or profile["target"] is not None):
        raise SpecError("release and source/target are mutually exclusive")
    return profile,origin


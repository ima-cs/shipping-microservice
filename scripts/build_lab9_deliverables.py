import argparse
import hashlib
import html
import json
import re
import subprocess
import textwrap
import zipfile
from pathlib import Path

from pypdf import PdfReader
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Image, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle, Preformatted

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / "docs/lab9-evidence/shipping"


def formatted(text):
    text = html.escape(text)
    text = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", r'\1 (\2)', text)
    text = re.sub(r"\*\*([^*]+)\*\*", r"<b>\1</b>", text)
    return text.replace("`", "")


def build_report(path, release):
    fonts = Path("C:/Windows/Fonts")
    pdfmetrics.registerFont(TTFont("Report", str(fonts / "arial.ttf")))
    pdfmetrics.registerFont(TTFont("Report-Bold", str(fonts / "arialbd.ttf")))
    pdfmetrics.registerFontFamily("Report", normal="Report", bold="Report-Bold", italic="Report", boldItalic="Report-Bold")
    styles = getSampleStyleSheet()
    for name in ("Normal", "BodyText", "Heading1", "Heading2", "Heading3", "Title"):
        styles[name].fontName = "Report-Bold" if name.startswith("Heading") or name == "Title" else "Report"
    styles["BodyText"].fontSize = 9.5
    styles["BodyText"].leading = 14
    styles["BodyText"].spaceAfter = 7
    styles["Heading1"].textColor = colors.HexColor("#153d70")
    styles["Heading2"].textColor = colors.HexColor("#153d70")
    styles.add(ParagraphStyle(name="SmallCell", parent=styles["BodyText"], fontSize=7.4, leading=10, spaceAfter=0))
    styles.add(ParagraphStyle(name="Caption", parent=styles["BodyText"], fontSize=8, alignment=TA_CENTER))
    story = [Spacer(1, 20 * mm), Paragraph("LAB 9", styles["Title"]), Paragraph("Résilience et sécurité des microservices", styles["Title"]), Spacer(1, 12 * mm), Paragraph("Microservice Shipping", styles["Heading1"]), Paragraph("Imane Ibnchakroune", styles["Heading2"]), Paragraph("Master Big Data &amp; Data Science<br/>Microservice-oriented Architectures<br/>Professeur : Zouheir BANOU<br/>30 décembre 2026", styles["BodyText"]), Spacer(1, 12 * mm), Paragraph("Compte rendu individuel — implémentation, expériences et preuves", styles["BodyText"]), Paragraph("Image : imaneibnchakroune9/shipping-service:3.0", styles["BodyText"]), PageBreak()]
    document = (ROOT / "docs/lab9-shipping-answers.md").read_text(encoding="utf-8")
    lines = document.splitlines()
    position = 0
    while position < len(lines):
        line = lines[position].strip()
        if not line:
            position += 1
            continue
        if line.startswith("|"):
            rows = []
            while position < len(lines) and lines[position].strip().startswith("|"):
                cells = [cell.strip() for cell in lines[position].strip().strip("|").split("|")]
                if not all(re.fullmatch(r"[-: ]+", cell) for cell in cells):
                    rows.append([Paragraph(formatted(cell), styles["SmallCell"]) for cell in cells])
                position += 1
            columns = max(len(row) for row in rows)
            table = Table(rows, colWidths=[175 * mm / columns] * columns, repeatRows=1, hAlign="LEFT")
            table.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e4edf8")), ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#bac9dc")), ("VALIGN", (0, 0), (-1, -1), "TOP"), ("BOTTOMPADDING", (0, 0), (-1, -1), 6), ("TOPPADDING", (0, 0), (-1, -1), 6)]))
            story.extend([table, Spacer(1, 4 * mm)])
            continue
        if line.startswith("#"):
            level = len(line) - len(line.lstrip("#"))
            if level > 1:
                story.append(Paragraph(formatted(line.lstrip("# ")), styles["Heading1" if level == 2 else "Heading2"]))
        elif line.startswith("- "):
            story.append(Paragraph("• " + formatted(line[2:]), styles["BodyText"]))
        elif not line.startswith("**Imane") and not line.startswith("Master Big") and not line.startswith("Professeur"):
            story.append(Paragraph(formatted(line), styles["BodyText"]))
        position += 1
    story.extend([PageBreak(), Paragraph("Résultats expérimentaux et publication", styles["Heading1"])])
    for key, value in release.items():
        story.append(Paragraph("<b>" + html.escape(str(key)) + "</b> : " + html.escape(str(value)), styles["BodyText"]))
    summary = EVIDENCE / "hpa-summary.md"
    if summary.exists():
        story.append(Paragraph("Mesures HPA", styles["Heading2"]))
        for line in summary.read_text(encoding="utf-8").splitlines():
            if line.strip() and not line.startswith("#"):
                story.append(Paragraph(formatted(line), styles["BodyText"]))
    for name, caption in (("jwt", "Figure 1 — Résultats HTTP JWT : accès direct et via Gateway."), ("mtls", "Figure 2 — Négociations mTLS réelles et tests de messagerie."), ("hpa-normal", "Figure 3 — Expérience normale : CPU et nombre de Pods mesurés."), ("hpa-flash", "Figure 4 — Expérience vente flash : décisions HPA et charge mesurées.")):
        source = EVIDENCE / (name + ".png")
        if source.exists():
            from PIL import Image as PillowImage
            width, height = PillowImage.open(source).size
            scale = min(175 * mm / width, 235 * mm / height)
            story.extend([PageBreak(), Paragraph(caption, styles["Heading2"]), Image(str(source), width=width * scale, height=height * scale), Paragraph("Capture authentique du visualiseur des transcriptions enregistrées, sans reconstitution de terminal. Les fichiers texte/JSON sources sont fournis dans l'archive.", styles["Caption"])])
    def footer(canvas, document):
        canvas.setFont("Report", 8)
        canvas.setFillColor(colors.HexColor("#506079"))
        canvas.drawString(18 * mm, 12 * mm, "Imane Ibnchakroune — Shipping — LAB 9")
        canvas.drawRightString(192 * mm, 12 * mm, str(document.page))
    SimpleDocTemplate(str(path), pagesize=A4, rightMargin=17 * mm, leftMargin=18 * mm, topMargin=17 * mm, bottomMargin=20 * mm, title="LAB 9 — Shipping — Imane Ibnchakroune", author="Imane Ibnchakroune").build(story, onFirstPage=footer, onLaterPages=footer)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("destination", type=Path)
    parser.add_argument("--release", type=Path, default=ROOT / ".tools/release-lab9.json")
    args = parser.parse_args()
    destination = args.destination.resolve()
    destination.mkdir(parents=True, exist_ok=True)
    release = json.loads(args.release.read_text(encoding="utf-8-sig"))
    pdf = destination / "Rapport_LAB9_Shipping_Imane_Ibnchakroune.pdf"
    archive = destination / "LAB9_Shipping_Imane_Ibnchakroune.zip"
    build_report(pdf, release)
    reader = PdfReader(str(pdf))
    text = "\n".join(page.extract_text() for page in reader.pages)
    assert len(reader.pages) >= 8 and all(term in text for term in ("Q1", "Q12", "Imane Ibnchakroune", "mTLS", "OAuth"))
    tracked = subprocess.run(["git", "-c", "safe.directory=" + ROOT.as_posix(), "ls-files", "-z"], cwd=ROOT, capture_output=True, check=True).stdout.decode().split("\0")
    files = [ROOT / name for name in tracked if name]
    files.extend(EVIDENCE.glob("*"))
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as output:
        output.write(pdf, pdf.name)
        output.writestr("release-lab9.json", json.dumps(release, indent=2, ensure_ascii=False))
        output.writestr("README_LIVRABLE.md", "# LAB 9 Shipping — Imane Ibnchakroune\n\nLe rapport PDF présente les réponses Q1–Q12 et les résultats réels.\nLe dossier shipping contient le code, Dockerfile, manifests Kubernetes et HPA, tests et preuves.\nVoir shipping/README.md pour la reproduction. Les secrets doivent être générés localement.\nrelease-lab9.json contient le commit main, la PR et le digest publiés.\n\nGitHub : https://github.com/ima-cs/shipping-microservice\nDocker Hub : https://hub.docker.com/r/imaneibnchakroune9/shipping-service/tags?name=3.0\n")
        seen = set()
        for source in files:
            if not source.is_file():
                continue
            relative = source.relative_to(ROOT)
            if source in seen:
                continue
            seen.add(source)
            assert not any(part in {"secrets", ".venv", ".git", ".tools", "__pycache__", ".pytest_cache"} for part in relative.parts)
            assert source.suffix.lower() not in {".key", ".pem", ".db", ".pyc", ".pfx", ".p12"}
            assert source.name != ".env"
            output.write(source, "shipping/" + relative.as_posix())
    with zipfile.ZipFile(archive) as output:
        assert output.testzip() is None
        for name in output.namelist():
            assert not Path(name).is_absolute() and ".." not in Path(name).parts
    print(json.dumps({"pdf": str(pdf), "pages": len(reader.pages), "zip": str(archive), "zipSha256": hashlib.sha256(archive.read_bytes()).hexdigest()}, indent=2))

import os
import mimetypes
from flask import Flask, render_template, request, jsonify, send_file, abort, redirect, url_for, Response
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import or_
from werkzeug.middleware.proxy_fix import ProxyFix

BASE_DIR = os.path.abspath(os.path.dirname(__file__))
MEDIA_DIR = os.path.join(BASE_DIR, "media")
DB_PATH = os.path.join(BASE_DIR, "tracks.db")

app = Flask(__name__)
app.wsgi_app = ProxyFix(app.wsgi_app)

app.config["SQLALCHEMY_DATABASE_URI"] = f"sqlite:///{DB_PATH}"
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
app.secret_key = os.environ.get("SECRET_KEY", "dev-secret")

db = SQLAlchemy(app)

class Track(db.Model):
    __tablename__ = "tracks"
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(240), nullable=False)
    artist = db.Column(db.String(240), nullable=False, default="Desconhecido")
    album = db.Column(db.String(240), nullable=True)
    genre = db.Column(db.String(120), nullable=True)
    cover_url = db.Column(db.String(500), nullable=True)       # capa
    audio_url = db.Column(db.String(800), nullable=True)       # URL remota (S3, Blob, etc.)
    is_local = db.Column(db.Boolean, default=True)             # True = arquivo em /media
    local_path = db.Column(db.String(500), nullable=True)      # caminho relativo a /media (ex: "lofi1.mp3")
    duration_sec = db.Column(db.Integer, nullable=True)        # opcional
    license_name = db.Column(db.String(240), nullable=True)    # ex: CC BY 4.0
    license_url = db.Column(db.String(500), nullable=True)     # link da licença/atribuição
    attribution = db.Column(db.String(500), nullable=True)     # “Artista — Título (link)”

def bootstrap():
    """Cria DB e insere faixas de exemplo se estiver vazio."""
    db.create_all()
    if Track.query.count() == 0:
        demo = [
            Track(
                title="Caminho Livre",
                artist="João Silva",
                album="Coleção CC",
                genre="MPB",
                cover_url="https://cdn.pixabay.com/photo/2015/04/23/22/00/tree-736885_1280.jpg",
                is_local=True,
                local_path="demo_lofi.mp3",   # coloque um arquivo em media/demo_lofi.mp3
                duration_sec=180,
                license_name="CC BY 4.0",
                license_url="https://creativecommons.org/licenses/by/4.0/",
                attribution="João Silva — Caminho Livre (CC BY 4.0)"
            ),
            Track(
                title="Sunrise Walk",
                artist="Public Domain Artist",
                album="Public Domain Collection",
                genre="Instrumental",
                cover_url="https://cdn.pixabay.com/photo/2016/11/29/02/08/beautiful-scenery-1867431_1280.jpg",
                is_local=False,
                audio_url="https://cdn.pixabay.com/download/audio/2022/03/15/audio_example.mp3?filename=example.mp3",
                duration_sec=210,
                license_name="Public Domain",
                license_url="https://creativecommons.org/publicdomain/zero/1.0/",
                attribution="Public Domain — Sunrise Walk"
            ),
        ]
        db.session.add_all(demo)
        db.session.commit()

@app.route("/")
def home():
    return render_template("index.html")

@app.get("/api/tracks")
def api_tracks():
    """Lista faixas com filtro por q (busca por título/autor/álbum/ gênero)."""
    q = request.args.get("q", "", type=str).strip()
    query = Track.query
    if q:
        like = f"%{q}%"
        query = query.filter(or_(
            Track.title.ilike(like),
            Track.artist.ilike(like),
            Track.album.ilike(like),
            Track.genre.ilike(like)
        ))
    query = query.order_by(Track.artist.asc(), Track.title.asc())
    items = query.all()
    return jsonify([
        {
            "id": t.id,
            "title": t.title,
            "artist": t.artist,
            "album": t.album,
            "genre": t.genre,
            "cover_url": t.cover_url,
            "is_local": t.is_local,
            "audio": url_for("stream_track", track_id=t.id, _external=True) if t.is_local else t.audio_url,
            "duration_sec": t.duration_sec,
            "license_name": t.license_name,
            "license_url": t.license_url,
            "attribution": t.attribution,
        } for t in items
    ])

@app.get("/stream/<int:track_id>")
def stream_track(track_id: int):
    """
    Fornece streaming com suporte a faixas locais, incluindo Range Requests (seek).
    Para faixas remotas (is_local=False), fazemos redirect para a URL pública (mais performático).
    """
    track = Track.query.get_or_404(track_id)
    if not track.is_local:
        if not track.audio_url:
            abort(404)
        return redirect(track.audio_url, code=302)

    # caminho do arquivo local
    if not track.local_path:
        abort(404)
    full_path = os.path.join(MEDIA_DIR, track.local_path)
    if not os.path.exists(full_path):
        abort(404)

    file_size = os.path.getsize(full_path)
    range_header = request.headers.get("Range", None)
    mime, _ = mimetypes.guess_type(full_path)
    if not mime:
        mime = "audio/mpeg"

    if range_header:
        # Parse do header Range: "bytes=start-end"
        bytes_unit, byte_range = range_header.split("=")
        if bytes_unit != "bytes":
            return abort(416)
        start_str, end_str = byte_range.split("-")
        try:
            start = int(start_str) if start_str else 0
            end = int(end_str) if end_str else file_size - 1
        except ValueError:
            return abort(416)

        start = max(0, start)
        end = min(end, file_size - 1)
        length = end - start + 1

        def generate():
            with open(full_path, "rb") as f:
                f.seek(start)
                remaining = length
                chunk = 8192
                while remaining > 0:
                    read_len = min(chunk, remaining)
                    data = f.read(read_len)
                    if not data:
                        break
                    remaining -= len(data)
                    yield data

        rv = Response(generate(), status=206, mimetype=mime)
        rv.headers.add("Content-Range", f"bytes {start}-{end}/{file_size}")
        rv.headers.add("Accept-Ranges", "bytes")
        rv.headers.add("Content-Length", str(length))
        return rv

    # Sem Range: envia o arquivo inteiro
    return send_file(full_path, mimetype=mime, as_attachment=False, conditional=True)

if __name__ == "__main__":
    os.makedirs(MEDIA_DIR, exist_ok=True)
    with app.app_context():
        bootstrap()
    app.run(debug=True)
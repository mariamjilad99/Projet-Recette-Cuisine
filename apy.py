from flask import Flask, jsonify, request
import oracledb

app = Flask(__name__)

# ============================================================
# CONFIG — bdel b les valeurs dyalek
# ============================================================
DB_USER     = "mon_projet"
DB_PASSWORD = "123"
DB_HOST     = "localhost"
DB_PORT     = 1521
DB_SERVICE  = "FREEPDB1"

def get_conn():
    return oracledb.connect(
        user=DB_USER,
        password=DB_PASSWORD,
        dsn=f"{DB_HOST}:{DB_PORT}/{DB_SERVICE}"
    )

# ============================================================
# TEST
# ============================================================
@app.route('/')
def index():
    return jsonify({"status": "API Recettes OK"})

# ============================================================
# RECETTES — GET ALL
# ============================================================
@app.route('/recettes')
def get_recettes():
    try:
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("""
            SELECT R.ID_RECETTE, R.NOM, C.NOM AS CATEGORIE, C.ID_CATEGORIE,
                   R.DIFFICULTE, R.DUREE_MINUTES, R.PERSONNES, R.DESCRIPTION
            FROM RECETTES R
            JOIN CATEGORIES C ON R.ID_CATEGORIE = C.ID_CATEGORIE
            ORDER BY R.ID_RECETTE
        """)
        recettes = []
        for row in cur.fetchall():
            recettes.append({
                "id": row[0], "nom": row[1], "categorie": row[2],
                "idCategorie": row[3], "difficulte": row[4],
                "dureeMinutes": row[5], "personnes": row[6],
                "description": row[7] or ""
            })
        cur.close(); conn.close()
        return jsonify(recettes)
    except Exception as e:
        return jsonify({"error": str(e)}), 500

# ============================================================
# RECETTES — GET BY ID
# ============================================================
@app.route('/recettes/<int:id>')
def get_recette(id):
    try:
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("""
            SELECT R.ID_RECETTE, R.NOM, C.NOM, C.ID_CATEGORIE,
                   R.DIFFICULTE, R.DUREE_MINUTES, R.PERSONNES, R.DESCRIPTION
            FROM RECETTES R JOIN CATEGORIES C ON R.ID_CATEGORIE = C.ID_CATEGORIE
            WHERE R.ID_RECETTE = :id
        """, {"id": id})
        row = cur.fetchone()
        if not row:
            return jsonify({"error": "Non trouvée"}), 404

        cur.execute("SELECT NOM_INGREDIENT FROM INGREDIENTS WHERE ID_RECETTE = :id ORDER BY ORDRE", {"id": id})
        ingredients = [r[0] for r in cur.fetchall()]

        cur.execute("SELECT DESCRIPTION FROM ETAPES WHERE ID_RECETTE = :id ORDER BY NUMERO_ETAPE", {"id": id})
        etapes = [r[0] for r in cur.fetchall()]

        cur.close(); conn.close()
        return jsonify({
            "id": row[0], "nom": row[1], "categorie": row[2],
            "idCategorie": row[3], "difficulte": row[4],
            "dureeMinutes": row[5], "personnes": row[6],
            "description": row[7] or "",
            "ingredients": ingredients, "etapes": etapes
        })
    except Exception as e:
        return jsonify({"error": str(e)}), 500

# ============================================================
# RECETTES — SEARCH
# ============================================================
@app.route('/recettes/search')
def search():
    query = request.args.get('q', '')
    try:
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("""
            SELECT R.ID_RECETTE, R.NOM, C.NOM, R.DIFFICULTE, R.DUREE_MINUTES
            FROM RECETTES R JOIN CATEGORIES C ON R.ID_CATEGORIE = C.ID_CATEGORIE
            WHERE UPPER(R.NOM) LIKE UPPER(:q)
               OR UPPER(C.NOM) LIKE UPPER(:q)
               OR UPPER(R.DIFFICULTE) LIKE UPPER(:q)
        """, {"q": f"%{query}%"})
        recettes = [{"id": r[0], "nom": r[1], "categorie": r[2], "difficulte": r[3], "dureeMinutes": r[4]} for r in cur.fetchall()]
        cur.close(); conn.close()
        return jsonify(recettes)
    except Exception as e:
        return jsonify({"error": str(e)}), 500

# ============================================================
# RECETTES — POST (ajouter)
# ============================================================
@app.route('/recettes', methods=['POST'])
def add_recette():
    data = request.json
    try:
        conn = get_conn()
        cur = conn.cursor()
        new_id_var = cur.var(int)
        cur.execute("""
            INSERT INTO RECETTES (NOM, DESCRIPTION, DIFFICULTE, DUREE_MINUTES, PERSONNES, ID_CATEGORIE, ID_USER)
            VALUES (:nom, :desc, :diff, :duree, :pers, :cat, :user)
            RETURNING ID_RECETTE INTO :new_id
        """, {
            "nom": data['nom'], "desc": data.get('description', ''),
            "diff": data['difficulte'], "duree": data['dureeMinutes'],
            "pers": data.get('personnes', 4), "cat": data['idCategorie'],
            "user": data.get('idUser', 1), "new_id": new_id_var
        })
        new_id = new_id_var.getvalue()[0]

        for i, ing in enumerate(data.get('ingredients', [])):
            cur.execute("INSERT INTO INGREDIENTS (ID_RECETTE, NOM_INGREDIENT, ORDRE) VALUES (:id, :nom, :ordre)",
                       {"id": new_id, "nom": ing, "ordre": i+1})

        for i, etape in enumerate(data.get('etapes', [])):
            cur.execute("INSERT INTO ETAPES (ID_RECETTE, DESCRIPTION, NUMERO_ETAPE) VALUES (:id, :desc, :num)",
                       {"id": new_id, "desc": etape, "num": i+1})

        conn.commit(); cur.close(); conn.close()
        return jsonify({"success": True, "id": new_id}), 201
    except Exception as e:
        return jsonify({"error": str(e)}), 500

# ============================================================
# RECETTES — PUT (modifier)
# ============================================================
@app.route('/recettes/<int:id>', methods=['PUT'])
def update_recette(id):
    data = request.json
    try:
        conn = get_conn()
        cur = conn.cursor()

        cur.execute("""
            UPDATE RECETTES
            SET NOM = :nom, DESCRIPTION = :desc, DIFFICULTE = :diff,
                DUREE_MINUTES = :duree, PERSONNES = :pers, ID_CATEGORIE = :cat
            WHERE ID_RECETTE = :id
        """, {
            "nom": data['nom'], "desc": data.get('description', ''),
            "diff": data['difficulte'], "duree": data['dureeMinutes'],
            "pers": data.get('personnes', 4), "cat": data['idCategorie'],
            "id": id
        })

        # Supprimer anciens ingrédients et étapes
        cur.execute("DELETE FROM INGREDIENTS WHERE ID_RECETTE = :id", {"id": id})
        cur.execute("DELETE FROM ETAPES WHERE ID_RECETTE = :id", {"id": id})

        # Réinsérer les nouveaux
        for i, ing in enumerate(data.get('ingredients', [])):
            cur.execute("INSERT INTO INGREDIENTS (ID_RECETTE, NOM_INGREDIENT, ORDRE) VALUES (:id, :nom, :ordre)",
                       {"id": id, "nom": ing, "ordre": i+1})

        for i, etape in enumerate(data.get('etapes', [])):
            cur.execute("INSERT INTO ETAPES (ID_RECETTE, DESCRIPTION, NUMERO_ETAPE) VALUES (:id, :desc, :num)",
                       {"id": id, "desc": etape, "num": i+1})

        conn.commit(); cur.close(); conn.close()
        return jsonify({"success": True})
    except Exception as e:
        return jsonify({"error": str(e)}), 500

# ============================================================
# RECETTES — DELETE (supprimer)
# ============================================================
@app.route('/recettes/<int:id>', methods=['DELETE'])
def delete_recette(id):
    try:
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("DELETE FROM RECETTES WHERE ID_RECETTE = :id", {"id": id})
        conn.commit(); cur.close(); conn.close()
        return jsonify({"success": True})
    except Exception as e:
        return jsonify({"error": str(e)}), 500

# ============================================================
# CATEGORIES — GET ALL
# ============================================================
@app.route('/categories')
def get_categories():
    try:
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("""
            SELECT C.ID_CATEGORIE, C.NOM, C.DESCRIPTION,
                   COUNT(R.ID_RECETTE) AS NB_RECETTES
            FROM CATEGORIES C
            LEFT JOIN RECETTES R ON C.ID_CATEGORIE = R.ID_CATEGORIE
            GROUP BY C.ID_CATEGORIE, C.NOM, C.DESCRIPTION
            ORDER BY C.ID_CATEGORIE
        """)
        categories = [{"id": r[0], "nom": r[1], "description": r[2] or "", "nbRecettes": r[3]} for r in cur.fetchall()]
        cur.close(); conn.close()
        return jsonify(categories)
    except Exception as e:
        return jsonify({"error": str(e)}), 500

# ============================================================
# CATEGORIES — POST (ajouter)
# ============================================================
@app.route('/categories', methods=['POST'])
def add_categorie():
    data = request.json
    try:
        conn = get_conn()
        cur = conn.cursor()
        new_id_var = cur.var(int)
        cur.execute("""
            INSERT INTO CATEGORIES (NOM, DESCRIPTION)
            VALUES (:nom, :desc)
            RETURNING ID_CATEGORIE INTO :new_id
        """, {"nom": data['nom'], "desc": data.get('description', ''), "new_id": new_id_var})
        new_id = new_id_var.getvalue()[0]
        conn.commit(); cur.close(); conn.close()
        return jsonify({"success": True, "id": new_id}), 201
    except Exception as e:
        return jsonify({"error": str(e)}), 500

# ============================================================
# CATEGORIES — PUT (modifier)
# ============================================================
@app.route('/categories/<int:id>', methods=['PUT'])
def update_categorie(id):
    data = request.json
    try:
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("""
            UPDATE CATEGORIES SET NOM = :nom, DESCRIPTION = :desc
            WHERE ID_CATEGORIE = :id
        """, {"nom": data['nom'], "desc": data.get('description', ''), "id": id})
        conn.commit(); cur.close(); conn.close()
        return jsonify({"success": True})
    except Exception as e:
        return jsonify({"error": str(e)}), 500

# ============================================================
# CATEGORIES — DELETE (supprimer)
# ============================================================
@app.route('/categories/<int:id>', methods=['DELETE'])
def delete_categorie(id):
    try:
        conn = get_conn()
        cur = conn.cursor()
        # Vérifier si des recettes utilisent cette catégorie
        cur.execute("SELECT COUNT(*) FROM RECETTES WHERE ID_CATEGORIE = :id", {"id": id})
        count = cur.fetchone()[0]
        if count > 0:
            return jsonify({"error": f"Impossible — {count} recette(s) utilisent cette catégorie"}), 400
        cur.execute("DELETE FROM CATEGORIES WHERE ID_CATEGORIE = :id", {"id": id})
        conn.commit(); cur.close(); conn.close()
        return jsonify({"success": True})
    except Exception as e:
        return jsonify({"error": str(e)}), 500

# ============================================================
# FAVORIS
# ============================================================
@app.route('/favoris/<int:user_id>')
def get_favoris(user_id):
    try:
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("""
            SELECT R.ID_RECETTE, R.NOM, C.NOM, R.DIFFICULTE, R.DUREE_MINUTES
            FROM FAVORIS F
            JOIN RECETTES R ON F.ID_RECETTE = R.ID_RECETTE
            JOIN CATEGORIES C ON R.ID_CATEGORIE = C.ID_CATEGORIE
            WHERE F.ID_USER = :uid
        """, {"uid": user_id})
        favoris = [{"id": r[0], "nom": r[1], "categorie": r[2], "difficulte": r[3], "dureeMinutes": r[4]} for r in cur.fetchall()]
        cur.close(); conn.close()
        return jsonify(favoris)
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route('/favoris', methods=['POST'])
def add_favori():
    data = request.json
    try:
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("INSERT INTO FAVORIS (ID_USER, ID_RECETTE) VALUES (:uid, :rid)",
                   {"uid": data['userId'], "rid": data['recetteId']})
        conn.commit(); cur.close(); conn.close()
        return jsonify({"success": True})
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route('/favoris/<int:user_id>/<int:recette_id>', methods=['DELETE'])
def delete_favori(user_id, recette_id):
    try:
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("DELETE FROM FAVORIS WHERE ID_USER = :uid AND ID_RECETTE = :rid",
                   {"uid": user_id, "rid": recette_id})
        conn.commit(); cur.close(); conn.close()
        return jsonify({"success": True})
    except Exception as e:
        return jsonify({"error": str(e)}), 500

# ============================================================
# STATISTIQUES (pour admin dashboard)
# ============================================================
@app.route('/stats')
def get_stats():
    try:
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("""
            SELECT
                (SELECT COUNT(*) FROM RECETTES) AS TOTAL_RECETTES,
                (SELECT COUNT(*) FROM CATEGORIES) AS TOTAL_CATEGORIES,
                (SELECT COUNT(*) FROM UTILISATEURS) AS TOTAL_USERS,
                (SELECT COUNT(*) FROM FAVORIS) AS TOTAL_FAVORIS,
                (SELECT ROUND(AVG(DUREE_MINUTES),1) FROM RECETTES) AS DUREE_MOYENNE
            FROM DUAL
        """)
        row = cur.fetchone()
        cur.close(); conn.close()
        return jsonify({
            "totalRecettes": row[0], "totalCategories": row[1],
            "totalUsers": row[2], "totalFavoris": row[3],
            "dureeMoyenne": row[4]
        })
    except Exception as e:
        return jsonify({"error": str(e)}), 500

# ============================================================
# RUN
# ============================================================
if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000, debug=True)

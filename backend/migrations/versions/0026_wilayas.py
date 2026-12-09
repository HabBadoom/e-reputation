"""Geography (docs/analytics.md, phase P9): the wilayas a mention names.

Revision ID: 0026_wilayas
Revises: 0025_analytics_views
Create Date: 2026-12-09

Mentions rarely carry a location, so AynPulse reads the wilayas *named in the text* (title +
text), in French/latin spelling or in Arabic. 58 wilayas (2019 administrative division).
Names that are also common words or first names need context: "Mascara", "Mila" and "Saïda"
only count as "wilaya de …" in latin script; Arabic "البيض" (eggs), "الوادي" (the valley),
"النعامة" (ostrich) only as "ولاية …"; Algiers as "Alger"/"Algiers" or "الجزائر العاصمة"/
"العاصمة", never "الجزائر" alone (Algeria). It is an indication of where people talk about a
brand, not the author's location.

- `wilayas`: reference table (code, French and Arabic names), readable by the app.
- `detect_wilayas(text)`: immutable function; `mentions.wilayas` generated column + GIN index.
"""

import os

from alembic import op

revision = "0026_wilayas"
down_revision = "0025_analytics_views"
branch_labels = None
depends_on = None

APP_ROLE = os.environ.get("REPINTEL_DB_APP_ROLE", "repintel_app")

PATTERNS = """
      ('01', '(^|[^[:alnum:]])(adrar)([^[:alnum:]]|$)|(أدرار|ادرار)([^ء-ي]|$)'),
      ('02', '(^|[^[:alnum:]])(chlef|chelif)([^[:alnum:]]|$)|(الشلف)([^ء-ي]|$)'),
      ('03', '(^|[^[:alnum:]])(laghouat)([^[:alnum:]]|$)|(الأغواط|الاغواط)([^ء-ي]|$)'),
      ('04', '(^|[^[:alnum:]])(oum[ -]el[ -]bouaghi)([^[:alnum:]]|$)|(أم البواقي|ام البواقي)([^ء-ي]|$)'),
      ('05', '(^|[^[:alnum:]])(batna)([^[:alnum:]]|$)|(باتنة|باتنه)([^ء-ي]|$)'),
      ('06', '(^|[^[:alnum:]])(b[eé]ja[iï]a)([^[:alnum:]]|$)|(بجاية|بجايه)([^ء-ي]|$)'),
      ('07', '(^|[^[:alnum:]])(biskra)([^[:alnum:]]|$)|(بسكرة|بسكره)([^ء-ي]|$)'),
      ('08', '(^|[^[:alnum:]])(b[eé]char)([^[:alnum:]]|$)|(ولاية بشار|مدينة بشار)([^ء-ي]|$)'),
      ('09', '(^|[^[:alnum:]])(blida)([^[:alnum:]]|$)|(البليدة|البليده)([^ء-ي]|$)'),
      ('10', '(^|[^[:alnum:]])(bouira)([^[:alnum:]]|$)|(البويرة|البويره)([^ء-ي]|$)'),
      ('11', '(^|[^[:alnum:]])(tamanrasset|tamanghasset)([^[:alnum:]]|$)|(تمنراست)([^ء-ي]|$)'),
      ('12', '(^|[^[:alnum:]])(t[eé]bessa)([^[:alnum:]]|$)|(تبسة|تبسه)([^ء-ي]|$)'),
      ('13', '(^|[^[:alnum:]])(tlemcen)([^[:alnum:]]|$)|(تلمسان)([^ء-ي]|$)'),
      ('14', '(^|[^[:alnum:]])(tiaret)([^[:alnum:]]|$)|(تيارت)([^ء-ي]|$)'),
      ('15', '(^|[^[:alnum:]])(tizi[ -]?ouzou)([^[:alnum:]]|$)|(تيزي وزو|تيزي وزّو)([^ء-ي]|$)'),
      ('16', '(^|[^[:alnum:]])(alger|algiers)([^[:alnum:]]|$)|(الجزائر العاصمة|العاصمة)([^ء-ي]|$)'),
      ('17', '(^|[^[:alnum:]])(djelfa)([^[:alnum:]]|$)|(الجلفة|الجلفه)([^ء-ي]|$)'),
      ('18', '(^|[^[:alnum:]])(jijel)([^[:alnum:]]|$)|(جيجل)([^ء-ي]|$)'),
      ('19', '(^|[^[:alnum:]])(s[eé]tif)([^[:alnum:]]|$)|(سطيف)([^ء-ي]|$)'),
      ('20', '(^|[^[:alnum:]])(wilaya de sa[iï]da)([^[:alnum:]]|$)|(ولاية سعيدة)([^ء-ي]|$)'),
      ('21', '(^|[^[:alnum:]])(skikda)([^[:alnum:]]|$)|(سكيكدة|سكيكده)([^ء-ي]|$)'),
      ('22', '(^|[^[:alnum:]])(sidi[ -]bel[ -]abb[eè]s)([^[:alnum:]]|$)|(سيدي بلعباس|سيدي بلعبّاس)([^ء-ي]|$)'),
      ('23', '(^|[^[:alnum:]])(annaba)([^[:alnum:]]|$)|(عنابة|عنابه)([^ء-ي]|$)'),
      ('24', '(^|[^[:alnum:]])(guelma)([^[:alnum:]]|$)|(قالمة|قالمه)([^ء-ي]|$)'),
      ('25', '(^|[^[:alnum:]])(constantine)([^[:alnum:]]|$)|(قسنطينة|قسنطينه)([^ء-ي]|$)'),
      ('26', '(^|[^[:alnum:]])(m[eé]d[eé]a)([^[:alnum:]]|$)|(المدية|المديه)([^ء-ي]|$)'),
      ('27', '(^|[^[:alnum:]])(mostaganem)([^[:alnum:]]|$)|(مستغانم)([^ء-ي]|$)'),
      ('28', '(^|[^[:alnum:]])(m''?sila)([^[:alnum:]]|$)|(المسيلة|المسيله)([^ء-ي]|$)'),
      ('29', '(^|[^[:alnum:]])(wilaya de mascara)([^[:alnum:]]|$)|(معسكر)([^ء-ي]|$)'),
      ('30', '(^|[^[:alnum:]])(ouargla)([^[:alnum:]]|$)|(ورقلة|ورقله)([^ء-ي]|$)'),
      ('31', '(^|[^[:alnum:]])(oran|wahran)([^[:alnum:]]|$)|(وهران)([^ء-ي]|$)'),
      ('32', '(^|[^[:alnum:]])(el[ -]bayadh)([^[:alnum:]]|$)|(ولاية البيض)([^ء-ي]|$)'),
      ('33', '(^|[^[:alnum:]])(illizi)([^[:alnum:]]|$)|(إليزي|اليزي)([^ء-ي]|$)'),
      ('34', '(^|[^[:alnum:]])(bordj[ -]bou[ -]arr[eé]ridj)([^[:alnum:]]|$)|(برج بوعريريج)([^ء-ي]|$)'),
      ('35', '(^|[^[:alnum:]])(boumerd[eè]s)([^[:alnum:]]|$)|(بومرداس)([^ء-ي]|$)'),
      ('36', '(^|[^[:alnum:]])(el[ -]tarf)([^[:alnum:]]|$)|(الطارف)([^ء-ي]|$)'),
      ('37', '(^|[^[:alnum:]])(tindouf)([^[:alnum:]]|$)|(تندوف)([^ء-ي]|$)'),
      ('38', '(^|[^[:alnum:]])(tissemsilt)([^[:alnum:]]|$)|(تيسمسيلت)([^ء-ي]|$)'),
      ('39', '(^|[^[:alnum:]])(el[ -]oued)([^[:alnum:]]|$)|(ولاية الوادي|وادي سوف)([^ء-ي]|$)'),
      ('40', '(^|[^[:alnum:]])(khenchela)([^[:alnum:]]|$)|(خنشلة|خنشله)([^ء-ي]|$)'),
      ('41', '(^|[^[:alnum:]])(souk[ -]ahras)([^[:alnum:]]|$)|(سوق أهراس|سوق اهراس)([^ء-ي]|$)'),
      ('42', '(^|[^[:alnum:]])(tipa[sz]a)([^[:alnum:]]|$)|(تيبازة|تيبازه)([^ء-ي]|$)'),
      ('43', '(^|[^[:alnum:]])(wilaya de mila)([^[:alnum:]]|$)|(ولاية ميلة)([^ء-ي]|$)'),
      ('44', '(^|[^[:alnum:]])(a[iï]n[ -]defla)([^[:alnum:]]|$)|(عين الدفلى)([^ء-ي]|$)'),
      ('45', '(^|[^[:alnum:]])(na[aâ]ma)([^[:alnum:]]|$)|(ولاية النعامة)([^ء-ي]|$)'),
      ('46', '(^|[^[:alnum:]])(a[iï]n[ -]t[eé]mouchent)([^[:alnum:]]|$)|(عين تموشنت)([^ء-ي]|$)'),
      ('47', '(^|[^[:alnum:]])(gharda[iï]a)([^[:alnum:]]|$)|(غرداية|غردايه)([^ء-ي]|$)'),
      ('48', '(^|[^[:alnum:]])(relizane)([^[:alnum:]]|$)|(غليزان)([^ء-ي]|$)'),
      ('49', '(^|[^[:alnum:]])(timimoun)([^[:alnum:]]|$)|(تيميمون)([^ء-ي]|$)'),
      ('50', '(^|[^[:alnum:]])(bordj[ -]badji[ -]mokhtar)([^[:alnum:]]|$)|(برج باجي مختار)([^ء-ي]|$)'),
      ('51', '(^|[^[:alnum:]])(ouled[ -]djellal)([^[:alnum:]]|$)|(أولاد جلال|اولاد جلال)([^ء-ي]|$)'),
      ('52', '(^|[^[:alnum:]])(b[eé]ni[ -]abb[eè]s)([^[:alnum:]]|$)|(بني عباس)([^ء-ي]|$)'),
      ('53', '(^|[^[:alnum:]])(in[ -]salah|a[iï]n[ -]salah)([^[:alnum:]]|$)|(عين صالح)([^ء-ي]|$)'),
      ('54', '(^|[^[:alnum:]])(in[ -]guezzam)([^[:alnum:]]|$)|(عين قزام)([^ء-ي]|$)'),
      ('55', '(^|[^[:alnum:]])(touggourt)([^[:alnum:]]|$)|(تقرت)([^ء-ي]|$)'),
      ('56', '(^|[^[:alnum:]])(djanet)([^[:alnum:]]|$)|(جانت)([^ء-ي]|$)'),
      ('57', '(^|[^[:alnum:]])(el[ -]m''?gh?a[iï]r)([^[:alnum:]]|$)|(المغير)([^ء-ي]|$)'),
      ('58', '(^|[^[:alnum:]])(el[ -]m[eé]ni[aâ]a)([^[:alnum:]]|$)|(المنيعة)([^ء-ي]|$)')"""

NAMES = """
      ('01', 'Adrar', 'أدرار'),
      ('02', 'Chlef', 'الشلف'),
      ('03', 'Laghouat', 'الأغواط'),
      ('04', 'Oum El Bouaghi', 'أم البواقي'),
      ('05', 'Batna', 'باتنة'),
      ('06', 'Béjaïa', 'بجاية'),
      ('07', 'Biskra', 'بسكرة'),
      ('08', 'Béchar', 'بشار'),
      ('09', 'Blida', 'البليدة'),
      ('10', 'Bouira', 'البويرة'),
      ('11', 'Tamanrasset', 'تمنراست'),
      ('12', 'Tébessa', 'تبسة'),
      ('13', 'Tlemcen', 'تلمسان'),
      ('14', 'Tiaret', 'تيارت'),
      ('15', 'Tizi Ouzou', 'تيزي وزو'),
      ('16', 'Alger', 'الجزائر'),
      ('17', 'Djelfa', 'الجلفة'),
      ('18', 'Jijel', 'جيجل'),
      ('19', 'Sétif', 'سطيف'),
      ('20', 'Saïda', 'سعيدة'),
      ('21', 'Skikda', 'سكيكدة'),
      ('22', 'Sidi Bel Abbès', 'سيدي بلعباس'),
      ('23', 'Annaba', 'عنابة'),
      ('24', 'Guelma', 'قالمة'),
      ('25', 'Constantine', 'قسنطينة'),
      ('26', 'Médéa', 'المدية'),
      ('27', 'Mostaganem', 'مستغانم'),
      ('28', 'M''Sila', 'المسيلة'),
      ('29', 'Mascara', 'معسكر'),
      ('30', 'Ouargla', 'ورقلة'),
      ('31', 'Oran', 'وهران'),
      ('32', 'El Bayadh', 'البيض'),
      ('33', 'Illizi', 'إليزي'),
      ('34', 'Bordj Bou Arréridj', 'برج بوعريريج'),
      ('35', 'Boumerdès', 'بومرداس'),
      ('36', 'El Tarf', 'الطارف'),
      ('37', 'Tindouf', 'تندوف'),
      ('38', 'Tissemsilt', 'تيسمسيلت'),
      ('39', 'El Oued', 'الوادي'),
      ('40', 'Khenchela', 'خنشلة'),
      ('41', 'Souk Ahras', 'سوق أهراس'),
      ('42', 'Tipaza', 'تيبازة'),
      ('43', 'Mila', 'ميلة'),
      ('44', 'Aïn Defla', 'عين الدفلى'),
      ('45', 'Naâma', 'النعامة'),
      ('46', 'Aïn Témouchent', 'عين تموشنت'),
      ('47', 'Ghardaïa', 'غرداية'),
      ('48', 'Relizane', 'غليزان'),
      ('49', 'Timimoun', 'تيميمون'),
      ('50', 'Bordj Badji Mokhtar', 'برج باجي مختار'),
      ('51', 'Ouled Djellal', 'أولاد جلال'),
      ('52', 'Béni Abbès', 'بني عباس'),
      ('53', 'In Salah', 'عين صالح'),
      ('54', 'In Guezzam', 'عين قزام'),
      ('55', 'Touggourt', 'تقرت'),
      ('56', 'Djanet', 'جانت'),
      ('57', 'El M''Ghair', 'المغير'),
      ('58', 'El Meniaa', 'المنيعة')"""


def upgrade() -> None:
    op.execute(f"""
    CREATE TABLE wilayas (
      code char(2) PRIMARY KEY,
      name_fr varchar(60) NOT NULL,
      name_ar varchar(60) NOT NULL
    );
    INSERT INTO wilayas (code, name_fr, name_ar) VALUES {NAMES};
    GRANT SELECT ON wilayas TO {APP_ROLE};

    CREATE FUNCTION detect_wilayas(t text) RETURNS text[]
      LANGUAGE sql IMMUTABLE PARALLEL SAFE AS $$
        SELECT coalesce(array_agg(code ORDER BY code), '{{}}') FROM (VALUES {PATTERNS}
        ) AS w(code, pat) WHERE lower(coalesce(t, '')) ~ w.pat
    $$;
    ALTER TABLE mentions ADD COLUMN wilayas text[] GENERATED ALWAYS AS
      (detect_wilayas(coalesce(title, '') || ' ' || coalesce(original_text, ''))) STORED;
    CREATE INDEX mentions_wilayas_idx ON mentions USING gin (wilayas);
    """)


def downgrade() -> None:
    op.execute("""
    ALTER TABLE mentions DROP COLUMN IF EXISTS wilayas;
    DROP FUNCTION IF EXISTS detect_wilayas(text);
    DROP TABLE IF EXISTS wilayas;
    """)

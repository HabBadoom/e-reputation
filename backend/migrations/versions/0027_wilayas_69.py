"""69 wilayas: the 11 created in 2025-2026 (codes 59-69).

Revision ID: 0027_wilayas_69
Revises: 0026_wilayas
Create Date: 2026-12-10

Law n° 26-06 of 4 April 2026 (Journal officiel n° 25) raised 11 administrative circumscriptions
to wilayas (approved by the Council of Ministers on 16 November 2025). Codes:
59 Aflou, 60 Barika, 61 El Kantara, 62 Bir El Ater, 63 El Aricha, 64 Ksar Chellala,
65 Aïn Oussara, 66 Messaad, 67 Ksar El Boukhari, 68 Bou Saâda, 69 El Abiodh Sidi Cheikh.

Adds them to `wilayas` and to `detect_wilayas()` (same rules as 0026; Arabic "مسعد" is also a
first name and "القنطرة" means "the bridge", so they only count as "ولاية مسعد" / "ولاية القنطرة"). The generated column is rebuilt so existing
mentions are read again.
"""

from alembic import op

revision = "0027_wilayas_69"
down_revision = "0026_wilayas"
branch_labels = None
depends_on = None

NEW = """
      ('59', 'Aflou', 'آفلو'),
      ('60', 'Barika', 'بريكة'),
      ('61', 'El Kantara', 'القنطرة'),
      ('62', 'Bir El Ater', 'بئر العاتر'),
      ('63', 'El Aricha', 'العريشة'),
      ('64', 'Ksar Chellala', 'قصر الشلالة'),
      ('65', 'Aïn Oussara', 'عين وسارة'),
      ('66', 'Messaad', 'مسعد'),
      ('67', 'Ksar El Boukhari', 'قصر البخاري'),
      ('68', 'Bou Saâda', 'بوسعادة'),
      ('69', 'El Abiodh Sidi Cheikh', 'الأبيض سيدي الشيخ')"""

PATTERNS_69 = """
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
      ('58', '(^|[^[:alnum:]])(el[ -]m[eé]ni[aâ]a)([^[:alnum:]]|$)|(المنيعة)([^ء-ي]|$)'),
      ('59', '(^|[^[:alnum:]])(aflou)([^[:alnum:]]|$)|(آفلو|أفلو|افلو)([^ء-ي]|$)'),
      ('60', '(^|[^[:alnum:]])(barika|brika)([^[:alnum:]]|$)|(بريكة|بريكه)([^ء-ي]|$)'),
      ('61', '(^|[^[:alnum:]])(el[ -]kantara)([^[:alnum:]]|$)|(ولاية القنطرة|مدينة القنطرة|القنطرة ببسكرة|القنطرة بسكرة)([^ء-ي]|$)'),
      ('62', '(^|[^[:alnum:]])(bir[ -]el[ -]ater)([^[:alnum:]]|$)|(بئر العاتر|بير العاتر)([^ء-ي]|$)'),
      ('63', '(^|[^[:alnum:]])(el[ -]aricha)([^[:alnum:]]|$)|(العريشة)([^ء-ي]|$)'),
      ('64', '(^|[^[:alnum:]])(ksar[ -]chellala)([^[:alnum:]]|$)|(قصر الشلالة)([^ء-ي]|$)'),
      ('65', '(^|[^[:alnum:]])(a[iï]n[ -]ouss[ae]ra)([^[:alnum:]]|$)|(عين وسارة)([^ء-ي]|$)'),
      ('66', '(^|[^[:alnum:]])(messaad)([^[:alnum:]]|$)|(ولاية مسعد)([^ء-ي]|$)'),
      ('67', '(^|[^[:alnum:]])(ksar[ -]el[ -]boukhari)([^[:alnum:]]|$)|(قصر البخاري)([^ء-ي]|$)'),
      ('68', '(^|[^[:alnum:]])(bou[ -]?sa[aâ]da)([^[:alnum:]]|$)|(بوسعادة|بو سعادة)([^ء-ي]|$)'),
      ('69', '(^|[^[:alnum:]])(el[ -]abiodh[ -]sidi[ -]cheikh)([^[:alnum:]]|$)|(الأبيض سيدي الشيخ|الابيض سيدي الشيخ)([^ء-ي]|$)')"""


def _rebuild(patterns: str) -> str:
    return f"""
    DROP INDEX IF EXISTS mentions_wilayas_idx;
    ALTER TABLE mentions DROP COLUMN IF EXISTS wilayas;
    CREATE OR REPLACE FUNCTION detect_wilayas(t text) RETURNS text[]
      LANGUAGE sql IMMUTABLE PARALLEL SAFE AS $$
        SELECT coalesce(array_agg(code ORDER BY code), '{{}}') FROM (VALUES {patterns}
        ) AS w(code, pat) WHERE lower(coalesce(t, '')) ~ w.pat
    $$;
    ALTER TABLE mentions ADD COLUMN wilayas text[] GENERATED ALWAYS AS
      (detect_wilayas(coalesce(title, '') || ' ' || coalesce(original_text, ''))) STORED;
    CREATE INDEX mentions_wilayas_idx ON mentions USING gin (wilayas);
    """


def upgrade() -> None:
    op.execute(f"INSERT INTO wilayas (code, name_fr, name_ar) VALUES {NEW};"
               + _rebuild(PATTERNS_69))


def downgrade() -> None:
    import importlib.util
    from pathlib import Path
    spec = importlib.util.spec_from_file_location(
        "wilayas_0026", Path(__file__).with_name("0026_wilayas.py"))
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    previous = module.PATTERNS
    op.execute(_rebuild(previous) + "DELETE FROM wilayas WHERE code >= '59';")

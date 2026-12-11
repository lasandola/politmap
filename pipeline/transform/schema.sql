-- Datenmodell des Monitors. Rat, Legislatur und Kanton sind Felder, damit beide Räte
-- und alle Legislaturen im selben Modell liegen.
-- Standard-SQL, damit ein späterer Wechsel auf PostgreSQL ohne Umbau geht.
-- Bei Änderungen SCHEMA_VERSION in parl_ws.py und den Wert unten erhöhen.

CREATE TABLE IF NOT EXISTS schema_version (
    version INTEGER PRIMARY KEY
);
INSERT INTO schema_version SELECT 3 WHERE NOT EXISTS (SELECT 1 FROM schema_version);

CREATE TABLE IF NOT EXISTS parl_group (
    council      VARCHAR NOT NULL,  -- NR oder SR
    group_code   VARCHAR NOT NULL,  -- z. B. S, G, GL, M-E, RL, V
    legislature  INTEGER NOT NULL,
    name         VARCHAR,
    seats        INTEGER,           -- aus den Einzelstimmen der Session abgeleitet
    PRIMARY KEY (council, group_code, legislature)
);

-- Ratsmitglieder: nur die ID. Namen braucht der Monitor nicht (Auswertung pro Fraktion).
-- Rat, Kanton, Partei und Fraktion gehören zur einzelnen Stimme, weil sie wechseln können.
-- Die IDs der Abstimmungen sind nur innerhalb eines Rats eindeutig.

CREATE TABLE IF NOT EXISTS vote (
    council         VARCHAR NOT NULL,
    vote_id         INTEGER NOT NULL,
    session_id      INTEGER NOT NULL,
    legislature     INTEGER NOT NULL,
    date            TIMESTAMP NOT NULL,
    subject         VARCHAR,        -- z. B. Gesamtabstimmung, Schlussabstimmung, Art. 1
    meaning_yes     VARCHAR,
    meaning_no      VARCHAR,
    business_id     INTEGER,
    business_number VARCHAR,
    business_title  VARCHAR,
    business_type   VARCHAR,
    draft_title     VARCHAR,
    draft_number    VARCHAR,        -- Nummer des Entwurfs (Vorlage) im Geschäft
    result          VARCHAR,        -- Resultat der Schnittstelle als JSON, unverändert
    downloaded_at   VARCHAR NOT NULL,
    PRIMARY KEY (council, vote_id)
);

CREATE TABLE IF NOT EXISTS ballot (
    council    VARCHAR NOT NULL,
    vote_id    INTEGER NOT NULL,
    member_id  INTEGER NOT NULL,
    token      VARCHAR NOT NULL,    -- Rohwert der Schnittstelle: + - = 0 E P
    decision   VARCHAR NOT NULL,    -- yes | no | abstain | absent | excused | president
    group_code VARCHAR,             -- Fraktion gemäss Stimmdatensatz dieser Abstimmung
    in_group   BOOLEAN NOT NULL,    -- false für Fraktionslose: nie in Fraktionsauswertungen
    party      VARCHAR,
    canton     VARCHAR,
    PRIMARY KEY (council, vote_id, member_id)
);

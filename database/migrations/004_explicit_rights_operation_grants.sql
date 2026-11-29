-- Machine-readable, operation-specific rights grants.
-- Empty arrays preserve least privilege for legacy review rows.
ALTER TABLE source_rights_reviews ADD COLUMN metadata_fields_json TEXT NOT NULL DEFAULT '[]'
  CHECK (json_valid(metadata_fields_json) AND json_type(metadata_fields_json) = 'array');
ALTER TABLE source_rights_reviews ADD COLUMN page_metadata_fields_json TEXT NOT NULL DEFAULT '[]'
  CHECK (json_valid(page_metadata_fields_json) AND json_type(page_metadata_fields_json) = 'array');
ALTER TABLE source_rights_reviews ADD COLUMN automated_processing_uses_json TEXT NOT NULL DEFAULT '[]'
  CHECK (json_valid(automated_processing_uses_json) AND json_type(automated_processing_uses_json) = 'array');

DROP TRIGGER IF EXISTS trg_sources_enable_requires_metadata_and_processing;
CREATE TRIGGER trg_sources_enable_requires_metadata_and_processing
BEFORE UPDATE OF enabled ON sources
WHEN NEW.enabled = 1
AND NOT EXISTS (
  SELECT 1 FROM source_rights_reviews r
  WHERE r.source_id = NEW.id
    AND r.id = (SELECT id FROM source_rights_reviews WHERE source_id = NEW.id ORDER BY reviewed_at DESC, id DESC LIMIT 1)
    AND r.rights_status <> 'disabled'
    AND r.metadata_status = 'approved'
    AND length(trim(coalesce(r.metadata_scope, ''))) > 0
    AND length(trim(coalesce(r.metadata_evidence, ''))) > 0
    AND EXISTS (SELECT 1 FROM json_each(r.metadata_fields_json) WHERE value = 'title')
    AND EXISTS (SELECT 1 FROM json_each(r.metadata_fields_json) WHERE value = 'published_at')
    AND r.automated_processing_status = 'approved'
    AND length(trim(coalesce(r.automated_processing_scope, ''))) > 0
    AND length(trim(coalesce(r.automated_processing_evidence, ''))) > 0
    AND EXISTS (SELECT 1 FROM json_each(r.automated_processing_uses_json) WHERE value = 'metadata_collection')
    AND r.review_due_at IS NOT NULL
    AND date(r.review_due_at) >= date('now')
    AND date(r.reviewed_at) <= date('now')
    AND (r.expires_at IS NULL OR date(r.expires_at) >= date('now'))
)
BEGIN
  SELECT RAISE(ABORT, 'source needs current explicit metadata fields and automated-processing operation grants');
END;

DROP TRIGGER IF EXISTS trg_sources_body_mode_requires_license;
CREATE TRIGGER trg_sources_body_mode_requires_license
BEFORE UPDATE OF enabled, collection_mode ON sources
WHEN NEW.enabled = 1 AND NEW.collection_mode = 'article_body'
AND NOT EXISTS (
  SELECT 1 FROM source_rights_reviews r
  WHERE r.source_id = NEW.id
    AND r.id = (SELECT id FROM source_rights_reviews WHERE source_id = NEW.id ORDER BY reviewed_at DESC, id DESC LIMIT 1)
    AND r.rights_status = 'licensed'
    AND length(trim(coalesce(r.licence_scope, ''))) > 0
    AND length(trim(coalesce(r.permission_evidence, ''))) > 0
    AND r.automated_processing_status = 'approved'
    AND EXISTS (SELECT 1 FROM json_each(r.automated_processing_uses_json) WHERE value = 'body_extraction')
    AND r.review_due_at IS NOT NULL
    AND date(r.review_due_at) >= date('now')
    AND date(r.reviewed_at) <= date('now')
    AND (r.expires_at IS NULL OR date(r.expires_at) >= date('now'))
)
BEGIN
  SELECT RAISE(ABORT, 'article-body mode needs a current explicit body-extraction grant');
END;

DROP TRIGGER IF EXISTS trg_sources_page_fetch_requires_permission;
CREATE TRIGGER trg_sources_page_fetch_requires_permission
BEFORE UPDATE OF enabled, article_page_fetch_enabled ON sources
WHEN NEW.enabled = 1 AND NEW.article_page_fetch_enabled = 1
AND NOT EXISTS (
  SELECT 1 FROM source_rights_reviews r
  WHERE r.source_id = NEW.id
    AND r.id = (SELECT id FROM source_rights_reviews WHERE source_id = NEW.id ORDER BY reviewed_at DESC, id DESC LIMIT 1)
    AND r.page_metadata_status = 'approved'
    AND length(trim(coalesce(r.page_metadata_scope, ''))) > 0
    AND length(trim(coalesce(r.page_metadata_evidence, ''))) > 0
    AND EXISTS (SELECT 1 FROM json_each(r.page_metadata_fields_json) WHERE value = 'title')
    AND r.automated_processing_status = 'approved'
    AND EXISTS (SELECT 1 FROM json_each(r.automated_processing_uses_json) WHERE value = 'page_metadata_extraction')
    AND r.review_due_at IS NOT NULL
    AND date(r.review_due_at) >= date('now')
    AND date(r.reviewed_at) <= date('now')
    AND (r.expires_at IS NULL OR date(r.expires_at) >= date('now'))
)
BEGIN
  SELECT RAISE(ABORT, 'article-page fetch needs explicit page metadata and extraction grants');
END;

-- A newly inserted review that omits a machine-readable grant must revoke an
-- already enabled source immediately, not merely rely on the next Engine run.
DROP TRIGGER IF EXISTS trg_rights_review_disables_invalid_source;
CREATE TRIGGER trg_rights_review_disables_invalid_source
AFTER INSERT ON source_rights_reviews
WHEN EXISTS (
  SELECT 1 FROM sources s
  WHERE s.id = NEW.source_id AND s.enabled = 1
    AND (
      NEW.rights_status = 'disabled'
      OR NEW.metadata_status <> 'approved'
      OR NOT EXISTS (SELECT 1 FROM json_each(NEW.metadata_fields_json) WHERE value = 'title')
      OR NOT EXISTS (SELECT 1 FROM json_each(NEW.metadata_fields_json) WHERE value = 'published_at')
      OR NEW.automated_processing_status <> 'approved'
      OR NOT EXISTS (SELECT 1 FROM json_each(NEW.automated_processing_uses_json) WHERE value = 'metadata_collection')
      OR (s.article_page_fetch_enabled = 1 AND (
        NEW.page_metadata_status <> 'approved'
        OR NOT EXISTS (SELECT 1 FROM json_each(NEW.page_metadata_fields_json) WHERE value = 'title')
        OR NOT EXISTS (SELECT 1 FROM json_each(NEW.automated_processing_uses_json) WHERE value = 'page_metadata_extraction')
      ))
      OR (s.collection_mode = 'article_body' AND (
        NEW.rights_status <> 'licensed'
        OR NOT EXISTS (SELECT 1 FROM json_each(NEW.automated_processing_uses_json) WHERE value = 'body_extraction')
      ))
    )
)
BEGIN
  UPDATE sources SET enabled = 0 WHERE id = NEW.source_id;
END;

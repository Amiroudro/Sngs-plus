import 'dart:convert';

import 'package:crypto/crypto.dart';

import '../models.dart';

const cachedBanglaKey = '_cached_bangla_json';

/// Checks the exact overlay approved with a versioned English edition.
Map<String, dynamic>? reviewedBangla(
  Map<String, dynamic> english,
  Edition edition,
  String raw,
) {
  final contract = english['publication_contract'];
  if (contract is! Map ||
      contract['version'] != 1 ||
      english['status'] != 'published' ||
      contract['bangla_sha256'] != sha256.convert(utf8.encode(raw)).toString()) {
    return null;
  }
  try {
    final overlay = jsonDecode(raw);
    if (overlay is! Map<String, dynamic> ||
        overlay['edition_date'] != edition.date ||
        overlay['language'] != 'bn' ||
        overlay['status'] != 'published') {
      return null;
    }
    final stories = overlay['stories'];
    final questions = overlay['mcqs'];
    if (stories is! Map || questions is! Map ||
        stories.length != edition.stories.length ||
        questions.length != edition.mcqs.length) {
      return null;
    }
    for (final story in edition.stories) {
      final copy = stories[story.id];
      if (copy is! Map || copy['translation_status'] != 'approved') {
        return null;
      }
    }
    for (final question in edition.mcqs) {
      if (questions['${question.no}'] is! Map) return null;
    }
    return overlay;
  } on FormatException {
    return null;
  }
}

Map<String, dynamic>? cachedReviewedBangla(
  Map<String, dynamic> english,
  Edition edition,
) {
  final raw = english[cachedBanglaKey];
  return raw is String ? reviewedBangla(english, edition, raw) : null;
}

void attachBangla(Edition edition, Map<String, dynamic> overlay) {
  final stories = overlay['stories'];
  if (stories is Map) {
    for (final story in edition.stories) {
      final copy = stories[story.id];
      if (copy is Map<String, dynamic>) story.bn = BnStory.fromJson(copy);
    }
  }
  final questions = overlay['mcqs'];
  if (questions is Map) {
    for (final question in edition.mcqs) {
      final copy = questions['${question.no}'];
      if (copy is Map<String, dynamic>) question.bn = BnMcq.fromJson(copy);
    }
  }
}

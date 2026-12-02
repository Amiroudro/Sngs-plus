import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:sarangsho_plus/models.dart';
import 'package:sarangsho_plus/screens/study_context_section.dart';

void main() {
  testWidgets('displays sourced Bangla timelines and connections', (tester) async {
    const source = 'https://example.org/evidence';
    final story = Story.fromJson({
      'id': 'CA01',
      'timeline': [
        {
          'date': '2015-12-12', 'title_bn': 'চুক্তি গৃহীত',
          'why_bn': 'সম্মেলনে চুক্তিটি গৃহীত হয়।', 'source_url': source,
        },
        {
          'date': '2016-11-04', 'title_bn': 'চুক্তি কার্যকর',
          'why_bn': 'চুক্তি কার্যকর হওয়ার তারিখ।', 'source_url': source,
        },
      ],
      'knowledge_map': {
        'nodes': [
          {'id': 'a', 'label_bn': 'নীতিসুদহার', 'source_url': source},
          {'id': 'b', 'label_bn': 'ঋণের খরচ', 'source_url': source},
        ],
        'edges': [
          {'from': 'a', 'to': 'b', 'label_bn': 'প্রভাব ফেলে', 'source_url': source},
          {'from': 'a', 'to': 'b', 'label_bn': 'সূত্রহীন সংযোগ'},
        ],
      },
    });
    await tester.pumpWidget(MaterialApp(
      home: Scaffold(body: SingleChildScrollView(child: StudyContextSection(
        timeline: story.timeline, knowledgeMap: story.knowledgeMap,
      ))),
    ));
    await tester.tap(find.text('জ্ঞানচিত্র'));
    await tester.pumpAndSettle();
    expect(find.text('নীতিসুদহার → ঋণের খরচ'), findsOneWidget);
    expect(find.text('সূত্রহীন সংযোগ'), findsNothing);
    await tester.tap(find.text('ঘটনাক্রম ও পটভূমি'));
    await tester.pumpAndSettle();
    expect(find.text('২০১৫-১২-১২'), findsOneWidget);
    expect(find.text('২০১৬-১১-০৪'), findsOneWidget);
  });
}

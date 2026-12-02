import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:sarangsho_plus/models.dart';
import 'package:sarangsho_plus/screens/concept_chain_section.dart';

void main() {
  testWidgets('renders sourced Bangla nodes and reveals the answer', (tester) async {
    final story = Story.fromJson({
      'id': 'CA01',
      'concept_chain': {
        'nodes': [
          for (final name in ['নীতিসুদহার', 'ঋণের খরচ'])
            {
              'id': name,
              'name_bn': name,
              'unverified': false,
              'facts': [
                {'text': 'ব্যাখ্যা', 'source_url': 'https://example.org/source'},
              ],
            },
          {'id': 'unverified', 'name_bn': 'দেখাবে না', 'unverified': true},
        ],
        'quizzes': {
          'ঋণের খরচ': [
            {
              'question': 'ঋণের খরচ কীভাবে বদলায়?',
              'options': ['কমতে পারে', 'বদলায় না'],
              'correct_index': 0,
            },
          ],
        },
      },
    });
    await tester.pumpWidget(MaterialApp(
      home: Scaffold(body: ConceptChainSection(chain: story.conceptChain!)),
    ));
    expect(find.text('ধারণার যোগসূত্র'), findsOneWidget);
    expect(find.text('দেখাবে না'), findsNothing);
    expect(find.text('সঠিক উত্তর: কমতে পারে'), findsNothing);
    await tester.tap(find.text('ঋণের খরচ কীভাবে বদলায়?'));
    await tester.pumpAndSettle();
    expect(find.text('সঠিক উত্তর: কমতে পারে'), findsOneWidget);
  });
}

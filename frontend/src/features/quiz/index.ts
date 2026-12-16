import type { FeatureModule } from '../../core/registry';
import { QuizScreen } from './QuizScreen';

export const quizModule: FeatureModule = { id: 'quiz', routes: [{ name: 'quiz', component: QuizScreen }] };

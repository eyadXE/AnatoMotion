import type { FeatureModule } from '../../core/registry';
import { ClassProgressScreen } from './ClassProgressScreen';
import { ModulesScreen } from './ModulesScreen';
import { TeacherHomeScreen } from './TeacherHomeScreen';

/** The teacher's side of the app, all operated by pointing (Phase IV item 1). */
export const teacherModule: FeatureModule = {
  id: 'teacher',
  routes: [
    { name: 'teacher', component: TeacherHomeScreen },
    { name: 'modules', component: ModulesScreen },
    { name: 'class', component: ClassProgressScreen },
  ],
};

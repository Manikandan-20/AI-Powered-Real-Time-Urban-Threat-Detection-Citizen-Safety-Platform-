export const ROLES = {
  ADMIN: 'ADMIN',
  OPERATOR: 'OPERATOR',
  CITIZEN: 'CITIZEN',
};

export const INCIDENT_TYPES = [
  'PERSON_DETECTED',
  'VIOLENCE',
  'HIGH_CROWD_DENSITY',
  'FIRE',
  'SMOKE',
  'EMERGENCY',
  'SUSPICIOUS_ACTIVITY',
  'OTHER',
];

export const INCIDENT_SEVERITIES = ['LOW', 'MEDIUM', 'HIGH', 'CRITICAL'];

export const INCIDENT_STATUSES = ['OPEN', 'IN_PROGRESS', 'RESOLVED', 'DISMISSED'];

export const EMERGENCY_CATEGORIES = [
  'Personal safety',
  'Accident',
  'Fire',
  'Medical emergency',
  'Suspicious activity',
  'Other',
];

export const EMERGENCY_STATUSES = [
  'PENDING',
  'ACKNOWLEDGED',
  'IN_PROGRESS',
  'RESOLVED',
  'DISMISSED',
];

export const CAMERA_STATUSES = ['ACTIVE', 'INACTIVE', 'MAINTENANCE'];

export const CAMERA_SOURCE_TYPES = ['UPLOAD', 'RTSP'];

export const ALERT_TYPES = [
  'VIOLENCE',
  'HIGH_CROWD_DENSITY',
  'FIRE',
  'SMOKE',
  'CITIZEN_SOS',
  'EMERGENCY_REPORT',
];

export const PROTOTYPE_NOTICE =
  "Academic prototype notice: SOS requests and emergency reports are delivered solely to the platform's administrator dashboard and do not directly contact police, fire, or ambulance services.";

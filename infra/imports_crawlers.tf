# Adoptar los recursos creados previamente en AWS Glue.
import {
  to = module.catalog.aws_glue_crawler.analytics["silver"]
  id = "ceiba-silver"
}

import {
  to = module.catalog.aws_glue_crawler.analytics["gold"]
  id = "ceiba-gold"
}
